# CI #536 patch-gate failure

Run `51025828117`, attempt 1, commit `a1f521a5d16cdbca929e46b4a84d6bdbb2de4039`.
The XNU Build step succeeded. The run then failed at `Verify our patches applied`
because `0404-marble-modem-pas-init-probe.patch` was skipped at
`bsd/dev/marble_ufs.c:928`.

The failure was a patch-context defect. The hunk omitted the closing brace for
`marble_log_start()` and expected the next declaration to be `static void`.
In the actual 0403-integrated source, the function closes before the comment
`/* Root device for rd=ufsroot0 (IOFindBSDRoot). */`.

The patch now includes both context lines. Validation against the #536 saved
XNU build tree confirms the UFS hunks apply. After applying 0404 to that tree,
`tools/test_marble_profile.py` passes under strict Clang with ASan/UBSan. The
full fixed-profile replay test also passes and checks that the PAS probe occurs
exactly once after `marble_log_config()` and before the ring thread starts.

The #536 diagnostic archive is kept local for source inspection and is not
committed. The public workflow published its own failure diagnostics.
