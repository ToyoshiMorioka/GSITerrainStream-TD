// 段階 1 つぶんの標高の画像を作る（GLSL Multi TOP の画素シェーダ。出力 1024×1024、32bit 浮動小数点）
// 入力 0〜15：カメラの周りの 4×4 枚の標高タイル（国土地理院 dem_png、256×256）
//   タイル (x, y) は、入力 (x mod 4) + (y mod 4) × 4 に置く（輪のように使い回す）。範囲がタイル 1 枚分ずれても、
//   読み替えるのは端の 4 枚だけで済む（16 枚を全部読み直すと、そのフレームが止まった）
// 出力：r = 標高（m）、g = このタイルがもう届いているか（1 / 0。0 の所は、描く時に 1 段粗い段階の高さを使う）
// 標高の式（国土地理院の仕様）：x = R·2^16 + G·2^8 + B。x < 2^23 なら 0.01x、x = 2^23 は無効、x > 2^23 なら 0.01(x − 2^24)
// 値は 2^24 未満の整数なので、整数で組み立ててから 0.01 を掛ける（32bit の浮動小数点でも誤差が出ない）

uniform vec4 uOrigin;   // xy = 範囲の北西の端のタイル番号を 4 で割った余り
uniform vec4 uValid0;   // 入力 16 個それぞれが、今の範囲のタイルを読み終えているか（uValid0.x = 0 番 … uValid3.w = 15 番）
uniform vec4 uValid1;
uniform vec4 uValid2;
uniform vec4 uValid3;

vec4 fetchTile(int i, ivec2 p)
{
	switch (i) {
		case 0: return texelFetch(sTD2DInputs[0], p, 0);
		case 1: return texelFetch(sTD2DInputs[1], p, 0);
		case 2: return texelFetch(sTD2DInputs[2], p, 0);
		case 3: return texelFetch(sTD2DInputs[3], p, 0);
		case 4: return texelFetch(sTD2DInputs[4], p, 0);
		case 5: return texelFetch(sTD2DInputs[5], p, 0);
		case 6: return texelFetch(sTD2DInputs[6], p, 0);
		case 7: return texelFetch(sTD2DInputs[7], p, 0);
		case 8: return texelFetch(sTD2DInputs[8], p, 0);
		case 9: return texelFetch(sTD2DInputs[9], p, 0);
		case 10: return texelFetch(sTD2DInputs[10], p, 0);
		case 11: return texelFetch(sTD2DInputs[11], p, 0);
		case 12: return texelFetch(sTD2DInputs[12], p, 0);
		case 13: return texelFetch(sTD2DInputs[13], p, 0);
		case 14: return texelFetch(sTD2DInputs[14], p, 0);
		case 15: return texelFetch(sTD2DInputs[15], p, 0);
	}
	return vec4(0.0);
}

float valid(int i)
{
	vec4 v = i < 4 ? uValid0 : i < 8 ? uValid1 : i < 12 ? uValid2 : uValid3;
	return v[i & 3];
}

layout(location = 0) out vec4 fragColor;

void main()
{
	ivec2 px = ivec2(gl_FragCoord.xy);            // 左下が原点（南西）
	int col = px.x / 256;
	int row = 3 - px.y / 256;                       // 行 0 が北
	int i = ((col + int(uOrigin.x)) & 3) + ((row + int(uOrigin.y)) & 3) * 4;
	// タイルの画像も左下が原点（南の行が y = 0）なので、そのまま読める
	ivec3 c = ivec3(fetchTile(i, px % 256).rgb * 255.0 + 0.5);
	int x = (c.r << 16) + (c.g << 8) + c.b;
	float h;
	if (x == 8388608)
		h = 0.0;                                    // 無効値（データの無い所）は 0 m にする
	else
		h = float(x < 8388608 ? x : x - 16777216) * 0.01;
	fragColor = vec4(h, valid(i), 0.0, 1.0);
}
