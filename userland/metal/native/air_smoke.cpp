// Offline only. Feed iPhoneOS AIR through the same compiler used by the bundle.
#include <air_to_nir/air_to_nir_cabi.h>
#include <cstdio>
#include <fstream>
#include <iterator>
#include <vector>

int main(int argc, char **argv) {
    if (argc != 2) return 2;
    std::ifstream input(argv[1], std::ios::binary);
    const std::vector<uint8_t> blob(std::istreambuf_iterator<char>(input), {});
    NmAirCompiler *compiler = nullptr;
    if (blob.empty() || nm_air_compiler_create(NM_AIR_CHIP_ADRENO_725, &compiler) != NM_AIR_OK ||
        !compiler || !nm_air_compiler_has_mesa_backend(compiler)) return 3;
    NmAirCompiledShader shaders[4]{};
    const char *names[] = {"marble_vertex", "marble_fragment", "marble_compute", "absent_entry"};
    bool ok = true;
    for (unsigned i = 0; i < 4; ++i) {
        NmAirCompileRequest req{};
        req.metallib_bytes = blob.data();
        req.metallib_size = blob.size();
        req.function_name = names[i];
        req.flags = NM_AIR_FLAG_BINDLESS | NM_AIR_FLAG_ALLOW_FP16 | NM_AIR_FLAG_VERIFY_MTLB_SHA;
        auto &shader = shaders[i];
        const auto status = nm_air_compile(compiler, &req, &shader);
        const auto &r = shader.reflection;
        std::printf("%s status=%d chip=%#x stage=%u IR3=%zu %s\n", names[i], status,
                    r.chip_id, r.stage, shader.ir3_byte_count,
                    shader.error_detail_utf8 ? shader.error_detail_utf8 : "");
        if (i == 3) {
            ok &= status == NM_AIR_ERR_FUNCTION_NOT_FOUND && !shader.ir3_bytes;
        } else {
            ok &= status == NM_AIR_OK && r.chip_id == NM_AIR_CHIP_ADRENO_725 && r.stage == i &&
                  shader.ir3_bytes && shader.ir3_byte_count >= 8 && !(shader.ir3_byte_count % 8) &&
                  shader.ir3_byte_count == r.binary_bytes;
        }
    }
    NmAirVsFsLinkage link{};
    if (ok) ok = nm_air_link_vs_fs(&shaders[0].reflection, &shaders[1].reflection, &link) == NM_AIR_OK;
    for (auto &shader : shaders) nm_air_shader_free(&shader);
    nm_air_compiler_destroy(compiler);
    std::puts(ok ? "PASS: A725 AIR, VS/FS linkage and missing-entry control" : "FAIL: AIR smoke");
    return ok ? 0 : 1;
}
