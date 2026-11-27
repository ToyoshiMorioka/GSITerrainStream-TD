# GSITerrainStream の中で毎フレーム動く処理（GSITerrainStream の中の DAT「runtime」に入る）
# gsi_exec（Execute DAT）が、フレームの始めに update(GSITerrainStream) を呼ぶ。
#
#   ・カメラの位置から、段階 k（ズーム Max Zoom − k）ごとに、カメラの周りの 4×4 枚のタイルを決める
#   ・標高のタイルと、写真のタイル（Photo がオンの時）を、同じ仕組みで扱う
#   ・手元（Cache Folder）に無いタイルは、裏のスレッドで国土地理院からダウンロードする（Python は通信と保存だけ。
#     画像の読み込みは Movie File In TOP、標高への変換は GLSL に任せる。Python で重い計算をすると描画が止まるため）
#   ・各段階の Movie File In 16 個のファイル名、届いたかどうか、範囲を、GLSL TOP・形を作る GLSL POP・材質に入れる
#   ・状況を Status に書く
#
# 世界の座標：x = 東（m）、y = 標高（m）、z = 南（m）。原点は Origin の経度・緯度。
# 地図のタイルと同じ Web メルカトルを、原点の緯度での 1 m に合わせて伸ばしている（原点から数十 km なら距離の誤差は小さい）

import math
import os
import queue
import threading
import urllib.error
import urllib.request

LEVELS = 4
EARTH = 40075016.686          # 赤道の長さ（m）
# タイルの種類：標高（dem）と写真（photo）。名前 → (URL、拡張子、各段階の Movie File In の名前の頭、GLSL TOP の名前の後ろ)
KINDS = {
	'dem': ('https://cyberjapandata.gsi.go.jp/xyz/dem_png/{z}/{x}/{y}.png', 'png', 't', 'height'),
	'photo': ('https://cyberjapandata.gsi.go.jp/xyz/seamlessphoto/{z}/{x}/{y}.jpg', 'jpg', 'p', 'photo'),
}
USER_AGENT = 'SPEKTRA-GSITerrainStream/0.2'


# ---------- 座標

def mercator(lon, lat):
	"""経度・緯度 → 0〜1 のメルカトル座標（x = 東へ、y = 南へ）。"""
	r = math.radians(lat)
	return (lon + 180.0) / 360.0, (1.0 - math.log(math.tan(r) + 1.0 / math.cos(r)) / math.pi) / 2.0


def inverse_mercator(mx, my):
	lon = mx * 360.0 - 180.0
	lat = math.degrees(math.atan(math.sinh(math.pi * (1.0 - 2.0 * my))))
	return lon, lat


def frame(ts):
	"""原点のメルカトル座標と、メルカトル 1 あたりの m（原点の緯度で）。"""
	lon0, lat0 = ts.par.Originlon.eval(), ts.par.Originlat.eval()
	mx0, my0 = mercator(lon0, lat0)
	return mx0, my0, EARTH * math.cos(math.radians(lat0))


# ---------- ダウンロード（裏のスレッド。TouchDesigner の部品には触らない）

class Downloader:
	def __init__(self, workers=6):
		self.todo = queue.Queue()
		self.done = queue.Queue()
		self.pending = set()
		self.lock = threading.Lock()
		self.ssl = None
		for _ in range(workers):
			threading.Thread(target=self._work, daemon=True).start()

	def request(self, key, url, path):
		with self.lock:
			if key in self.pending:
				return
			self.pending.add(key)
		self.todo.put((key, url, path))

	def finished(self, limit=64):
		out = []
		while len(out) < limit:
			try:
				out.append(self.done.get_nowait())
			except queue.Empty:
				break
		with self.lock:
			for key, _ in out:
				self.pending.discard(key)
		return out

	def _context(self):
		# TouchDesigner の Python（macOS）は OS のルート証明書を見つけられないので、付属の certifi を使う
		import ssl
		try:
			import certifi
			return ssl.create_default_context(cafile=certifi.where())
		except Exception:
			return ssl.create_default_context()

	def _work(self):
		while True:
			key, url, path = self.todo.get()
			state = 'error'
			try:
				if self.ssl is None:
					self.ssl = self._context()
				req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
				with urllib.request.urlopen(req, timeout=15, context=self.ssl) as r:
					data = r.read()
				os.makedirs(os.path.dirname(path), exist_ok=True)
				tmp = path + '.part'
				with open(tmp, 'wb') as f:
					f.write(data)
				os.replace(tmp, path)       # 書きかけのファイルを Movie File In が読まないように
				state = 'ok'
			except urllib.error.HTTPError as e:
				if e.code == 404:
					# 海などデータの無い所。印のファイルを置き、次からは取りに行かない
					os.makedirs(os.path.dirname(path), exist_ok=True)
					open(path + '.none', 'w').close()
					state = 'none'
			except Exception:
				state = 'error'
			self.done.put((key, state))


_DL = None


def downloader():
	global _DL
	if _DL is None:
		_DL = Downloader()
	return _DL


# ---------- タイルのファイル

def cache_dir(ts):
	d = ts.par.Cachefolder.eval()
	return d if d else os.path.join(project.folder, 'gsi_cache')


def tile_path(ts, kind, key):
	z, x, y = key
	return os.path.join(cache_dir(ts), kind, str(z), str(x), '{}.{}'.format(y, KINDS[kind][1]))


def blank_path(ts, kind):
	"""タイルが無い所（海など）と、まだ届いていない所の代わりに読む 256×256 の画像。
	標高は 0 m（RGB = 0, 0, 0）、写真は海の色。"""
	p = os.path.join(cache_dir(ts), 'blank_{}.png'.format(kind))
	if not os.path.exists(p):
		os.makedirs(os.path.dirname(p), exist_ok=True)
		ts.op('blank_' + kind).save(p)
	return p


def short_path(p):
	"""project.folder の中なら、そこからの相対パスにする（.toe を別の所へ写しても、ファイル名が切れない）。"""
	base = project.folder
	try:
		r = os.path.relpath(p, base)
	except ValueError:
		return p                  # Windows で別のドライブ
	return p if r.startswith('..') else r.replace(os.sep, '/')


def tile_state(ts, kind, key):
	p = tile_path(ts, kind, key)
	if os.path.exists(p):
		return 'ok'
	if os.path.exists(p + '.none'):
		return 'none'
	return None


# ---------- 段階

def window(ts, k, cam_mx, cam_my):
	"""段階 k の 4×4 枚の左上（北西）のタイル番号と、ズーム。"""
	z = ts.par.Maxzoom.eval() - k
	n = 2 ** z
	return z, int(round(cam_mx * n)) - 2, int(round(cam_my * n)) - 2


def rect(ts, z, tx0, ty0):
	"""段階の範囲（西の端 x、北の端 z、一辺）（m）。"""
	mx0, my0, C = frame(ts)
	n = 2 ** z
	return ((tx0 / n - mx0) * C, (ty0 / n - my0) * C, 4.0 / n * C)


def set_vec(o, name, vals):
	"""Vectors ページの、名前が name の uniform に値を入れる。"""
	for i in range(o.seq.vec.numBlocks):
		if getattr(o.par, 'vec{}name'.format(i)).eval() == name:
			for c, v in zip('xyzw', vals):
				p = getattr(o.par, 'vec{}value{}'.format(i, c))
				if p.val != v:
					p.val = v
			return


def slot_of(key):
	"""タイル (x, y) を置く入力の番号。4 で割った余りで決める（範囲がずれても、残るタイルは同じ所に残る）。"""
	_, x, y = key
	return (x % 4) + (y % 4) * 4


def assign(ts, kind, k, slot, key):
	"""段階 k の slot 番の Movie File In に、タイル key を読ませる。読ませられれば True（まだ届いていなければ False）。"""
	st = tile_state(ts, kind, key)
	if st is None:
		downloader().request((kind,) + key, KINDS[kind][0].format(z=key[0], x=key[1], y=key[2]), tile_path(ts, kind, key))
		return False
	path = short_path(tile_path(ts, kind, key) if st == 'ok' else blank_path(ts, kind))
	mf = ts.op('L{}_{}{}'.format(k, KINDS[kind][2], slot))
	if mf.par.file.eval() != path:
		mf.par.file = path
	return True


# ---------- 毎フレーム

_STATE = {}       # 部品ごとの、今どのタイルを読ませてあるか（.toe には保存しない。開き直したら全部読ませ直す）


def photo_max_zoom(ts):
	"""写真のいちばん細かいズーム。いちばん細かい段階だけ、1 段粗い段階の写真で描ける（Max Zoom − 1 まで）。"""
	return max(ts.par.Photomaxzoom.eval(), ts.par.Maxzoom.eval() - 1)


def update(ts):
	st = _STATE.setdefault(ts.path, {})
	cam = ts.par.Camera.eval()
	if cam is None:
		ts.par.Status = 'Camera に Camera COMP を指定してください'
		return
	mx0, my0, C = frame(ts)
	pos = cam.worldTransform * tdu.Position(0, 0, 0)
	cam_mx, cam_my = mx0 + pos.x / C, my0 + pos.z / C
	lon, lat = inverse_mercator(cam_mx, cam_my)

	# 段階ごとの 4×4 枚。粗い段階から先に、標高を写真より先に頼む（形が先に出て、遠くまで早く埋まる）
	kinds = ['dem'] + (['photo'] if ts.par.Photo.eval() else [])
	wins = st.get('windows', {})
	loaded = st.get('loaded', {})         # (種類, k, slot) → 今その入力に読ませてあるタイル
	todo = []
	pmax = photo_max_zoom(ts)
	for kind in kinds:
		for k in reversed(range(LEVELS)):
			z, tx0, ty0 = window(ts, k, cam_mx, cam_my)
			wins[k] = (z, tx0, ty0)
			if kind == 'photo' and z > pmax:
				continue                  # この段階の写真は使わない（1 段粗い段階の写真で描く）。ダウンロードもしない
			for row in range(4):
				for col in range(4):
					key = (z, tx0 + col, ty0 + row)
					i = slot_of(key)
					if loaded.get((kind, k, i)) != key:
						todo.append((kind, k, i, key))
	# 1 フレームに読み替える枚数に上限を付ける（読み込みは描画と同じ流れで行われるので、まとめて読むと止まる）
	budget = ts.par.Loadsperframe.eval()
	for kind, k, i, key in todo:
		if budget <= 0:
			break
		if assign(ts, kind, k, i, key):
			loaded[(kind, k, i)] = key
			budget -= 1
	downloader().finished()               # 届いた知らせを捨てる（ファイルがあるかは毎フレーム調べる）
	st['windows'], st['loaded'] = wins, loaded
	valid = {}
	for kind in kinds:
		for k in range(LEVELS):
			z, tx0, ty0 = wins[k]
			if kind == 'photo' and z > pmax:
				continue
			for row in range(4):
				for col in range(4):
					key = (z, tx0 + col, ty0 + row)
					i = slot_of(key)
					valid[(kind, k, i)] = 1.0 if loaded.get((kind, k, i)) == key else 0.0

	# 範囲と、届いたかどうかを、GLSL TOP・GLSL POP・材質に入れる
	rects = [rect(ts, *wins[k]) for k in range(LEVELS)]
	hs = ts.par.Heightscale.eval()
	sun = (ts.par.Sunx.eval(), ts.par.Suny.eval(), ts.par.Sunz.eval())
	fog = (ts.par.Skyr.eval(), ts.par.Skyg.eval(), ts.par.Skyb.eval(), ts.par.Fogdistance.eval())
	for k in range(LEVELS):
		for kind in kinds:
			stitch = ts.op('L{}_{}'.format(k, KINDS[kind][3]))
			set_vec(stitch, 'uOrigin', (float(wins[k][1] % 4), float(wins[k][2] % 4), 0.0, 0.0))
			for b in range(4):
				set_vec(stitch, 'uValid{}'.format(b), tuple(valid.get((kind, k, b * 4 + j), 0.0) for j in range(4)))
		coarse = rects[k + 1] + (1.0,) if k + 1 < LEVELS else (0.0, 0.0, 1.0, 0.0)
		inner = rects[k - 1] + (1.0,) if k > 0 else (0.0, 0.0, 1.0, 0.0)
		morph = (ts.par.Morph.eval(), hs, 0.0, 0.0)
		shape = ts.op('L{}_shape'.format(k))
		set_vec(shape, 'uRect', rects[k] + (float(k),))
		set_vec(shape, 'uCoarse', coarse)
		set_vec(shape, 'uMorph', morph)
		set_vec(ts.op('L{}_inner'.format(k)), 'uInner', inner)
		mat = ts.op('mat{}'.format(k))      # 付属の材質（Material が空の時に使う）
		set_vec(mat, 'uRect', rects[k] + (float(k),))
		set_vec(mat, 'uCoarse', coarse)
		set_vec(mat, 'uMorph', morph)
		set_vec(mat, 'uSun', sun + (0.0,))
		set_vec(mat, 'uFog', fog)
		set_vec(mat, 'uPhoto', (1.0 if ts.par.Photo.eval() else 0.0, ts.par.Photoshade.eval(),
		                        1.0 if wins[k][0] > pmax else 0.0, 0.0))

	waiting = sum(1 for v in valid.values() if v < 0.5)
	m_per_px = C / (256 * 2 ** ts.par.Maxzoom.eval())
	text = '経度 {:.4f}・緯度 {:.4f}・高さ {:.0f} m／足元 1 画素 {:.1f} m、範囲 {:.0f} km 四方／読み込み待ち {} 枚'.format(
		lon, lat, pos.y, m_per_px, rects[-1][2] / 1000.0, waiting)
	if ts.par.Status.eval() != text:
		ts.par.Status = text
