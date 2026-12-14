#include <metal_stdlib>
using namespace metal;

struct Varying { float4 position [[position]]; float2 uv; };

vertex Varying marble_vertex(uint index [[vertex_id]]) {
    float2 uv = float2((index << 1) & 2, index & 2);
    return { float4(uv * 2.0f - 1.0f, 0.0f, 1.0f), uv };
}

fragment float4 marble_fragment(Varying in [[stage_in]]) {
    return float4(in.uv, 0.5f, 1.0f);
}

kernel void marble_compute(device uint *out [[buffer(0)]], uint i [[thread_position_in_grid]]) {
    out[i] = (i * 17u) ^ 0x725u;
}
