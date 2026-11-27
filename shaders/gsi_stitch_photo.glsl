// 段階 1 つぶんの写真の画像を作る（GLSL Multi TOP の画素シェーダ。出力 1024×1024）
// 入力 0〜15：カメラの周りの 4×4 枚の写真タイル（国土地理院 全国最新写真（シームレス）、256×256）
//   置き方は ts_stitch.glsl と同じ（タイル (x, y) は入力 (x mod 4) + (y mod 4) × 4）
// 出力：rgb = 写真の色、a = このタイルがもう届いているか（0 の所は、描く時に 1 段粗い段階の写真を使う）

uniform vec4 uOrigin;   // xy = 範囲の北西の端のタイル番号を 4 で割った余り
uniform vec4 uValid0;   // 入力 16 個それぞれが、今の範囲のタイルを読み終えているか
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
	ivec2 px = ivec2(gl_FragCoord.xy);
	int col = px.x / 256;
	int row = 3 - px.y / 256;
	int i = ((col + int(uOrigin.x)) & 3) + ((row + int(uOrigin.y)) & 3) * 4;
	fragColor = vec4(fetchTile(i, px % 256).rgb, valid(i));
}
