// 段階 1 つぶんの地形の形を作る（GLSL POP、点ごと）
// 入力：平らな格子（Grid POP、XY 平面、−0.5〜0.5）
// 出力：P = 世界の座標（x = 東 m、y = 標高 m、z = 南 m）、N = 法線
// 範囲の外側の帯では、1 段粗い段階の高さへなめらかに寄せる（CDLOD のモーフ）→ 段階の境目に段差や隙間が出ない。
// まだタイルが届いていない所も、粗い段階の高さを使う
// uniform・sampler（GLSL POP が Vectors・Samplers ページから宣言する）
//   uRect：この段階の範囲（x = 西の端、y = 北の端（z）、z = 一辺 m）
//   uCoarse：1 段粗い段階の範囲（同じ形）、w = 粗い段階があるか
//   uMorph：x = 寄せる帯の幅（範囲の一辺に対する割合）、y = 標高の倍率
//   sHeight：この段階の標高（r = m、g = 届いているか）、sCoarse：1 段粗い段階の標高

vec2 coarseUV(vec3 w)
{
	return vec2((w.x - uCoarse.x) / uCoarse.z, 1.0 - (w.z - uCoarse.y) / uCoarse.z);
}

// 標高の画像の傾きから法線を求める（x = 東、z = 南。画像の上が北）
vec3 gradNormal(sampler2D s, vec2 uv, float size)
{
	vec2 texel = 1.0 / vec2(textureSize(s, 0));
	float hl = textureLod(s, uv - vec2(texel.x, 0.0), 0.0).r;
	float hr = textureLod(s, uv + vec2(texel.x, 0.0), 0.0).r;
	float hd = textureLod(s, uv - vec2(0.0, texel.y), 0.0).r;
	float hu = textureLod(s, uv + vec2(0.0, texel.y), 0.0).r;
	float step = size * texel.x;
	return normalize(vec3(-(hr - hl) * uMorph.y, 2.0 * step, -(hd - hu) * uMorph.y));
}

void main()
{
	const uint id = TDIndex();
	if (id >= TDNumElements())
		return;
	vec2 uv = TDIn_P().xy + 0.5;                    // u = 東へ、v = 北へ
	vec3 w = vec3(uRect.x + uv.x * uRect.z, 0.0, uRect.y + (1.0 - uv.y) * uRect.z);
	vec4 h = textureLod(sHeight, uv, 0.0);
	vec2 cuv = coarseUV(w);
	float t = 0.0;
	if (uCoarse.w > 0.5) {
		float d = min(min(uv.x, 1.0 - uv.x), min(uv.y, 1.0 - uv.y));
		t = 1.0 - smoothstep(0.0, uMorph.x, d);
		if (h.g < 0.5) t = 1.0;                     // まだ届いていないタイル
	}
	float hc = uCoarse.w > 0.5 ? textureLod(sCoarse, cuv, 0.0).r : h.r;
	w.y = mix(h.r, hc, t) * uMorph.y;
	vec3 n = gradNormal(sHeight, uv, uRect.z);
	if (uCoarse.w > 0.5 && t > 0.0)
		n = normalize(mix(n, gradNormal(sCoarse, cuv, uCoarse.z), t));
	P[id] = w;
	N[id] = n;
}
