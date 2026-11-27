# GSITerrainStream の部品（tox）と見本を組む
# 国土地理院の標高タイルと写真タイルを、カメラの周りの必要な分だけ裏でダウンロードし、4 段階の細かさで描く
# 形（標高での持ち上げ）は POP で作るので、材質は自由に替えられる（Material が空なら付属の材質）
#
# 使い方（TouchDesigner 2025）:
#   このフォルダに .toe を保存してから、Textport（Alt+T / Option+T）に次の1行を貼って Enter
#   exec(open(project.folder + '/build_gsi.py', encoding='utf-8').read())
#
# /project1/gsi_sample が作られる（同名があれば作り直す）。中の GSITerrainStream が部品、out が結果。
# 部品は tox/GSITerrainStream.tox にも書き出す。
# 京都（四条烏丸）を原点に、北へ飛ぶカメラで描く。タイルは project.folder/gsi_cache に保存される。
# 出典：国土地理院「地理院タイル（標高タイル、全国最新写真（シームレス））」を加工して作成

import os

ROOT = globals().get('GSI_ROOT', project.folder)
SHADERS = os.path.join(ROOT, 'shaders')
LEVELS = 4
GRID = 512          # 段階 1 つの格子の分割数（標高の画像 1024 画素に対して 2 画素ごと）
problems = []


def setp(o, **kw):
	for name, v in kw.items():
		p = getattr(o.par, name, None)
		if p is None:
			problems.append('{}: パラメータ {} が見つからない'.format(o.path, name))
			continue
		try:
			if isinstance(v, str) and v.startswith('='):
				p.expr = v[1:]
				p.mode = ParMode.EXPRESSION
			else:
				p.val = v
		except Exception as e:
			problems.append('{}.{} = {!r}: {}'.format(o.path, name, v, e))


def at(o, x, y):
	o.nodeX, o.nodeY = int(x), int(y)
	return o


def text_dat(base, name, path, x, y, language='glsl'):
	d = base.create(textDAT, name)
	d.text = open(path, encoding='utf-8').read()
	setp(d, language=language)
	return at(d, x, y)


def num_par(page, name, label, val, lo, hi, integer=False):
	p = (page.appendInt if integer else page.appendFloat)(name, label=label)[0]
	p.normMin, p.normMax = lo, hi
	p.default = p.val = val
	return p


def tidy_labels(comp):
	"""ラベル「名前（説明）」を、ラベル = 名前、ヘルプ（マウスを乗せると出る説明）= 説明 に分ける。
	パラメータの欄が文章になって読みづらいので、ラベルは短い名前だけにする。"""
	for p in comp.customPars:
		lab = p.label
		i = lab.find('（')
		if i > 0 and lab.endswith('）'):
			p.help = lab[i + 1:-1]
			p.label = lab[:i].strip()


def gsi_pars(ts):
	s = ts.appendCustomPage('Terrain')
	s.appendCOMP('Camera', label='Camera（このカメラの周りを読み込む）')
	num_par(s, 'Originlon', 'Origin Lon（原点の経度。世界の座標 0, 0 になる所）', 135.7595, 122, 154)
	num_par(s, 'Originlat', 'Origin Lat（原点の緯度）', 35.0036, 20, 46)
	num_par(s, 'Maxzoom', 'Max Zoom（いちばん細かい段階のズーム。14 で 1 画素約 8 m）', 14, 8, 14, integer=True)
	num_par(s, 'Heightscale', 'Height Scale（標高の倍率）', 1.0, 0, 5)
	num_par(s, 'Loadsperframe', 'Loads Per Frame（1 フレームに読み替えるタイルの枚数の上限）', 4, 1, 64, integer=True)
	num_par(s, 'Morph', 'Morph（段階の外側の、粗い段階へ寄せる帯の幅。範囲の一辺に対する割合）', 0.15, 0.02, 0.4)
	p = s.appendToggle('Photo', label='Photo（地表に写真（地理院タイル 全国最新写真）を貼る）')[0]
	p.default = p.val = True
	num_par(s, 'Photomaxzoom', 'Photo Max Zoom（写真のいちばん細かいズーム。13 にすると、いちばん細かい段階も 13 の写真で描く。ズームで撮影が違い、切り替わる時に色が変わるのを防ぐ。Max Zoom − 1 まで）', 13, 8, 14, integer=True)
	p = s.appendFolder('Cachefolder', label='Cache Folder（タイルを保存する所。空なら project.folder/gsi_cache）')[0]
	p.default = p.val = ''
	l = ts.appendCustomPage('Look')
	l.appendMAT('Material', label='Material（地形に使う材質。空なら付属の材質（写真・陰影・空気遠近））')
	for n, lab, v in (('Sun', 'Sun（光源へ向かう向き）', (0.5, 0.6, -0.4)),):
		ps = l.appendXYZ(n, label=lab)
		for p, x in zip(ps, v):
			p.default = p.val = x
	ps = l.appendRGB('Sky', label='Sky（空と、遠くが溶ける色）')
	for p, x in zip(ps, (0.62, 0.72, 0.84)):
		p.default = p.val = x
	num_par(l, 'Photoshade', 'Photo Shade（写真に日の光の陰影を足す強さ。0 = 写真のまま）', 0.5, 0, 1)
	num_par(l, 'Fogdistance', 'Fog Distance（空気遠近の距離。m）', 25000, 1000, 100000)
	i = ts.appendCustomPage('Info')
	p = i.appendStr('Status', label='Status（状況）')[0]
	p.readOnly = True


def glsl_pop(ts, name, dat, x, y):
	g = at(ts.create(glslPOP, name), x, y)
	for dd in list(g.docked):
		dd.destroy()
	setp(g, computedat=dat.name)
	return g


def build_gsi(base):
	ts = base.create(baseCOMP, 'GSITerrainStream')
	ts.par.parentshortcut = 'GSITerrainStream'
	gsi_pars(ts)
	tidy_labels(ts)
	# --- 動かす仕組み（左上）
	rt = text_dat(ts, 'runtime', os.path.join(ROOT, 'scripts', 'gsi_runtime.py'), -800, 600, 'python')
	ex = at(ts.create(executeDAT, 'gsi_exec'), -600, 600)
	ex.text = ('# フレームの始めに、要るタイルを決めて読ませる（中身は runtime）\n'
	           'def onFrameStart(frame):\n'
	           '\top(\'runtime\').module.update(parent())\n'
	           '\treturn\n')
	setp(ex, framestart=True, active=True)
	d_sd = text_dat(ts, 'stitch_dem', os.path.join(SHADERS, 'gsi_stitch_dem.glsl'), -800, 400)
	d_sp = text_dat(ts, 'stitch_photo', os.path.join(SHADERS, 'gsi_stitch_photo.glsl'), -600, 400)
	d_sh = text_dat(ts, 'shape', os.path.join(SHADERS, 'gsi_shape.glsl'), -400, 400)
	d_in = text_dat(ts, 'inner', os.path.join(SHADERS, 'gsi_inner.glsl'), -200, 400)
	d_v = text_dat(ts, 'material_vertex', os.path.join(SHADERS, 'gsi_material_vertex.glsl'), 0, 400)
	d_p = text_dat(ts, 'material_pixel', os.path.join(SHADERS, 'gsi_material_pixel.glsl'), 200, 400)
	# タイルが無い所（海など）と、まだ届いていない所の代わりに読む画像（runtime がファイルに書き出す）
	blank = at(ts.create(constantTOP, 'blank_dem'), 400, 600)
	setp(blank, colorr=0, colorg=0, colorb=0, alpha=1, outputresolution='custom', resolutionw=256, resolutionh=256)
	blankp = at(ts.create(constantTOP, 'blank_photo'), 400, 400)
	setp(blankp, colorr=0.12, colorg=0.2, colorb=0.27, alpha=1, outputresolution='custom', resolutionw=256, resolutionh=256)

	# --- 段階ごとに 1 段（上から細かい順）：標高のタイル → 写真のタイル → 形（POP）→ 材質とジオメトリ
	ROWH = 760
	merge = at(ts.create(mergePOP, 'all_levels'), 3000, 0)
	for k in range(LEVELS):
		y0 = -k * ROWH
		tops = {}
		for kind, prefix, name, outname, dat, fmt, x0 in (('dem', 't', 'height', 'out', d_sd, 'rgba32float', -800),
		                                                  ('photo', 'p', 'photo', 'pout', d_sp, 'rgba8fixed', 400)):
			movies = []
			for i in range(16):
				m = at(ts.create(moviefileinTOP, 'L{}_{}{}'.format(k, prefix, i)), x0 + (i % 4) * 130, y0 - (i // 4) * 120)
				setp(m, file='')
				movies.append(m)
			st = at(ts.create(glslmultiTOP, 'L{}_{}'.format(k, name)), x0 + 560, y0)
			for dd in list(st.docked):
				dd.destroy()
			for i, m in enumerate(movies):
				st.inputConnectors[i].connect(m)
			setp(st, pixeldat=dat.name, format=fmt, outputresolution='custom', resolutionw=1024, resolutionh=1024,
			     inputfiltertype='nearest')
			st.seq.vec.numBlocks = 5
			setp(st, vec0name='uOrigin')
			for b in range(4):
				setp(st, **{'vec{}name'.format(b + 1): 'uValid{}'.format(b)})
			out = at(ts.create(nullTOP, 'L{}_{}'.format(k, outname)), x0 + 720, y0)
			out.inputConnectors[0].connect(st)
			tops[kind] = out
		coarse = min(k + 1, LEVELS - 1)
		# 形：平らな格子 → 標高で持ち上げる → 細かい段階と重なる三角形に印 → 消す
		grid = at(ts.create(gridPOP, 'L{}_grid'.format(k)), 1600, y0)
		setp(grid, surftype='triangles', rows=GRID + 1, cols=GRID + 1, sizex=1, sizey=1)
		shape = glsl_pop(ts, 'L{}_shape'.format(k), d_sh, 1760, y0)
		shape.inputConnectors[0].connect(grid)
		setp(shape, attrclass='point', outputattrs='P N')
		shape.seq.vec.numBlocks = 3
		for i, n in enumerate(('uRect', 'uCoarse', 'uMorph')):
			setp(shape, **{'vec{}name'.format(i): n, 'vec{}type'.format(i): 'vec4'})
		shape.seq.sampler.numBlocks = 2
		for j, (n, top) in enumerate((('sHeight', tops['dem'].name), ('sCoarse', 'L{}_out'.format(coarse)))):
			setp(shape, **{'sampler{}name'.format(j): n, 'sampler{}top'.format(j): top,
			               'sampler{}filter'.format(j): 'linear'})
		inner = glsl_pop(ts, 'L{}_inner'.format(k), d_in, 1920, y0)
		inner.inputConnectors[0].connect(shape)
		setp(inner, attrclass='primitive', outputattrs='Keep')
		inner.seq.attr.numBlocks = 1
		setp(inner, attr0name='custom', attr0customname='Keep', attr0type='float', attr0numcomps='1', attr0value0=1)
		inner.seq.vec.numBlocks = 1
		setp(inner, vec0name='uInner', vec0type='vec4')
		cut = at(ts.create(deletePOP, 'L{}_cut'.format(k)), 2080, y0)
		cut.inputConnectors[0].connect(inner)
		setp(cut, entity='primitive')
		cut.seq.attr.numBlocks = 1
		setp(cut, attr0inattr='Keep', attr0func='lt', attr0value=0.5)
		lout = at(ts.create(nullPOP, 'L{}_pop'.format(k)), 2240, y0)
		lout.inputConnectors[0].connect(cut)
		merge.inputConnectors[k].connect(lout)
		# 付属の材質
		mat = at(ts.create(glslMAT, 'mat{}'.format(k)), 2400, y0 - 160)
		for dd in list(mat.docked):
			dd.destroy()
		setp(mat, vdat=d_v.name, pdat=d_p.name)
		mat.seq.sampler.numBlocks = 4
		for j, (n, top) in enumerate((('sHeight', 'L{}_out'.format(k)), ('sCoarse', 'L{}_out'.format(coarse)),
		                              ('sPhoto', 'L{}_pout'.format(k)), ('sCoarsePhoto', 'L{}_pout'.format(coarse)))):
			setp(mat, **{'sampler{}name'.format(j): n, 'sampler{}top'.format(j): top, 'sampler{}extendu'.format(j): 'hold',
			             'sampler{}extendv'.format(j): 'hold', 'sampler{}filter'.format(j): 'linear'})
		names = ['uRect', 'uCoarse', 'uMorph', 'uSun', 'uFog', 'uPhoto']
		mat.seq.vec.numBlocks = len(names)
		for i, n in enumerate(names):
			setp(mat, **{'vec{}name'.format(i): n})
		# ジオメトリ（材質のすぐ下）。中は、この段階の形を指すだけ
		geo = at(ts.create(geometryCOMP, 'level{}'.format(k)), 2400, y0 - 320)
		for c in list(geo.children):
			c.destroy()
		sel = geo.create(selectPOP, 'shape')
		setp(sel, pop='../L{}_pop'.format(k))
		sel.render = sel.display = True
		setp(geo, material="=parent().par.Material.eval() or parent().op('mat{}')".format(k))
	# 4 段階をまとめた形（POP の出力。ほかの POP につなぎたい時用）
	o = at(ts.create(outPOP, 'out1'), 3160, 0)
	o.inputConnectors[0].connect(merge)
	return ts


def build():
	parent_comp = op('/project1') or root
	old = parent_comp.op('gsi_sample')
	if old:
		old.destroy()
	base = parent_comp.create(baseCOMP, 'gsi_sample')
	base.nodeX, base.nodeY = 0, -2000
	ts = at(build_gsi(base), 0, 0)
	os.makedirs(os.path.join(ROOT, 'tox'), exist_ok=True)
	ts.save(os.path.join(ROOT, 'tox', 'GSITerrainStream.tox'))

	# 北へ飛ぶカメラ（京都の街 → 北山）。clock の秒数 × 速さで進む。30 km 進んだら戻る
	rates = at(base.create(constantCHOP, 'rates'), 0, -200)
	setp(rates, const0name='t', const0value=1)
	clock = at(base.create(speedCHOP, 'clock'), 200, -200)
	clock.inputConnectors[0].connect(rates)
	cam = at(base.create(cameraCOMP, 'cam1'), 400, 0)
	SPEED = 120.0
	setp(cam, near=5, far=120000, fov=50, viewanglemethod='horzfov',
	     tx="=1500 * math.sin(op('clock')['t'] * 0.03)", ty=1100,
	     tz="=-((op('clock')['t'] * {}) % 30000)".format(SPEED), rx=-12, ry="=10 * math.sin(op('clock')['t'] * 0.03)")
	setp(ts, Camera=cam.name)
	render = at(base.create(renderTOP, 'render1'), 600, 0)
	setp(render, camera=cam.name, geometry=' '.join('GSITerrainStream/level{}'.format(k) for k in range(LEVELS)),
	     outputresolution='custom', resolutionw=1280, resolutionh=720, antialias='aa4',
	     bgcolorr="=parent().op('GSITerrainStream').par.Skyr", bgcolorg="=parent().op('GSITerrainStream').par.Skyg",
	     bgcolorb="=parent().op('GSITerrainStream').par.Skyb", bgcolora=1)
	# 材質を替える例：GSITerrainStream の Material に wire と入れると、線で描く（空に戻すと付属の材質）
	wire = at(base.create(wireframeMAT, 'wire'), 0, -400)
	setp(wire, colorr=0.1, colorg=0.9, colorb=0.6)
	out = at(base.create(nullTOP, 'out'), 800, 0)
	out.inputConnectors[0].connect(render)
	out.viewer = True
	print('----', base.path)
	if problems:
		print('次の設定は手動で確認してください:')
		for p in problems:
			print('  -', p)
	else:
		print('組みました。', base.path + '/out', 'を見てください。')
	return base


build()
