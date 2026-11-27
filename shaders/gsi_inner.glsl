// 1 段細かい段階と重なる三角形に印を付ける（GLSL POP、三角形ごと）。後ろの Delete POP が Keep が 0 の三角形を消す
// 重なる所は細かい段階が描くので、粗い段階からは消す。境目の下では格子 1 マスぶん重ねて残し、隙間を隠す
// uInner：1 段細かい段階の範囲（x = 西の端、y = 北の端（z）、z = 一辺 m）、w = あるか

void main()
{
	const uint id = TDIndex();
	if (id >= TDNumElements())
		return;
	vec2 c = vec2(0.0);
	uint n = TDInputNumVertsPerPrim();
	for (uint i = 0u; i < n; i++)
		c += TDInPoint_P(0, TDInputPointIndex(0, TDInputPrimVertsStartIndex() + i)).xz;
	c /= float(n);
	float keep = 1.0;
	if (uInner.w > 0.5) {
		float m = uInner.z / 256.0;
		if (c.x > uInner.x + m && c.x < uInner.x + uInner.z - m && c.y > uInner.y + m && c.y < uInner.y + uInner.z - m)
			keep = 0.0;
	}
	Keep[id] = keep;
}
