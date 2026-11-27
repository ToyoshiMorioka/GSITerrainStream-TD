// GSITerrainStream の付属の材質（GLSL MAT）の頂点シェーダ
// 形はもう持ち上がっている（GLSL POP で）。世界の座標とカメラの位置を画素シェーダへ渡すだけ

out Vertex
{
	vec3 world;
	vec3 camPos;     // TDCameraIndex は頂点シェーダでしか使えないので、ここで渡す
} oVert;

void main()
{
	vec4 w = TDDeform(TDPos());
	oVert.world = w.xyz;
	oVert.camPos = uTDMats[TDCameraIndex()].camInverse[3].xyz;
	gl_Position = TDWorldToProj(w);
}
