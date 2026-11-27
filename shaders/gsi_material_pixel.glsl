// GSITerrainStream の付属の材質（GLSL MAT）の画素シェーダ
// 色は写真（Photo がオンで、写真が届いている所）、無ければ標高と傾きで決めた色。法線は標高の画像の傾きから求める
// （格子より細かい起伏まで陰影が出る）。境目の帯と、まだ届いていない所では、1 段粗い段階の写真と傾きを混ぜる。
// 日の光と空の明るさで陰影を付け（写真にはもともと影が写っているので、Photo Shade の分だけ足す）、遠くは空の色へ溶かす

uniform vec4 uRect;      // この段階の範囲：x = 西の端、y = 北の端（z）、z = 一辺（m）
uniform vec4 uCoarse;    // 1 段粗い段階の範囲、w = あるか
uniform vec4 uMorph;     // x = 寄せる帯の幅、y = 標高の倍率
uniform vec3 uSun;       // 日の光の向き（光源へ向かう向き）
uniform vec4 uFog;       // rgb = 空の色、a = 空気遠近の距離（m）
uniform vec4 uPhoto;     // x = 写真を使うか、y = 写真に陰影を足す強さ（0 = 写真のまま）、
                         // z = この段階の写真を使わず、1 段粗い段階の写真を使うか（Photo Max Zoom より細かい段階）

uniform sampler2D sHeight;
uniform sampler2D sCoarse;
uniform sampler2D sPhoto;         // この段階の写真（a = 届いているか）
uniform sampler2D sCoarsePhoto;

in Vertex
{
	vec3 world;
	vec3 camPos;
} iVert;

layout(location = 0) out vec4 fragColor;

vec3 normalFrom(sampler2D s, vec2 uv, float size)
{
	vec2 texel = 1.0 / vec2(textureSize(s, 0));
	float hl = texture(s, uv - vec2(texel.x, 0.0)).r;
	float hr = texture(s, uv + vec2(texel.x, 0.0)).r;
	float hd = texture(s, uv - vec2(0.0, texel.y)).r;
	float hu = texture(s, uv + vec2(0.0, texel.y)).r;
	float step = size * texel.x;
	return normalize(vec3(-(hr - hl) * uMorph.y, 2.0 * step, -(hd - hu) * uMorph.y));
}

void main()
{
	TDCheckDiscard();
	vec3 w = iVert.world;
	vec2 uv = vec2((w.x - uRect.x) / uRect.z, 1.0 - (w.z - uRect.y) / uRect.z);
	vec2 cuv = vec2((w.x - uCoarse.x) / uCoarse.z, 1.0 - (w.z - uCoarse.y) / uCoarse.z);
	float t = 0.0;
	if (uCoarse.w > 0.5) {
		float d = min(min(uv.x, 1.0 - uv.x), min(uv.y, 1.0 - uv.y));
		t = 1.0 - smoothstep(0.0, uMorph.x, d);
		if (texture(sHeight, uv).g < 0.999) t = 1.0;
	}
	vec3 n = normalFrom(sHeight, uv, uRect.z);
	if (t > 0.0)
		n = normalize(mix(n, normalFrom(sCoarse, cuv, uCoarse.z), t));

	float sun = max(dot(n, normalize(uSun)), 0.0);
	float sky = 0.5 + 0.5 * n.y;
	float hgt = w.y / max(uMorph.y, 1e-3);
	vec3 low = vec3(0.30, 0.38, 0.26), high = vec3(0.45, 0.40, 0.32), rock = vec3(0.42, 0.41, 0.40);
	vec3 base = mix(low, high, smoothstep(50.0, 900.0, hgt));
	base = mix(base, rock, smoothstep(0.55, 0.85, 1.0 - n.y));
	if (hgt < 0.5) base = vec3(0.18, 0.25, 0.32);         // 海・湖（標高 0 付近）
	vec3 light = sun * vec3(1.0, 0.96, 0.9) * 1.1 + sky * vec3(0.35, 0.42, 0.5);
	vec3 col = base * light;
	if (uPhoto.x > 0.5) {
		vec4 ph = texture(sPhoto, uv);
		float tp = ph.a < 0.999 ? 1.0 : t;
		if (uPhoto.z > 0.5)
			tp = 1.0;          // 写真は 1 段粗い段階のものだけ（ズームで写真の撮影が違い、切り替わる時に色が変わるため）
		if (uCoarse.w > 0.5 && tp > 0.0)
			ph = mix(ph, texture(sCoarsePhoto, cuv), tp);
		if (ph.a > 0.5)
			col = ph.rgb * mix(vec3(1.0), light * 0.9, uPhoto.y);
	}
	float f = 1.0 - exp(-distance(iVert.camPos, w) / max(uFog.a, 1.0));
	col = mix(col, uFog.rgb, f);
	fragColor = TDOutputSwizzle(vec4(col, 1.0));
}
