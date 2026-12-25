# 0408 active SMP2P candidate build

0408 is built from the completed local 0407 tree with the active outbound SMP2P
module added to `bsd/conf/files.arm64` and `marble_adsp.c`. The local full
kernel build completed with the build-directory-only `python -> python3`
compatibility shim. The active codec host test passed strict Clang with
ASan/UBSan for allocation, reuse, master-kernel publication, doorbell, mutex
failure and doorbell failure paths.

The frozen raw kernel is 17,698,336 bytes with SHA-256
`698661bb69a96005766e1b9fadfbf67e151e93fe7ca2fd08b9472d1998af4b00`.
The final Android boot-v4 image is 160,538,624 bytes with SHA-256
`0d9e2265d770ce9eb546534a4fc4413355174c3f61635a777e87a84935c5b920`.
The payload SHA-256 is
`499b20d926d6ab261a6a87c0c7668b638140c21e73e6a7ef7b716c3c468e78a7`.

The static verifier passed with `device_access=false`, 10 kernel segments, 30
MDT load segments, one CNTP replacement and unique 0408 active markers.
