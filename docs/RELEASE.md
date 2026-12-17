# Release provenance

## Linux door 0.9.4-preview.3

This release contains the POSIX door for Synchronet and Mystic, with no new native Windows binaries. The packaged door matches the build used for 24- and 25-row caller tests on Eternal BBS. From the tagged source, run `python3 packaging/build-release.py --posix-only --output dist` to create the ZIP and SHA256SUMS. MajorBBS sysops should use the matching module and companion from 0.9.3-preview.3.

## Original preview 0.9.3-preview.3

Version 0.9.3-preview.3 is an audited clean source snapshot. Internal development
history contained private machine/deployment records and is deliberately excluded.
Original files and uncommitted changes were privately inventoried before release;
no internal history was rewritten or overwritten. The public Git commit/tag is
the canonical source revision. Each ZIP includes a filtered BUILD-MANIFEST.json
with that source commit, source file hashes, client version/build and artifact
hashes. SDK pin: fa5c3a0b4d202568e5757ff4e524713a1cbf2960.

Source was audited for secrets, private addresses/hostnames, credential-bearing
configurations, private lab transcripts and nonredistributable vendor material.
Only original source/test doubles, public documentation, placeholders and the
project's own compiled module/companion are published. No SDK libraries, BBS host
binaries, databases, activation codes, private keys or real board tokens are assets.

Release acceptance includes the original 109-test suite, native self-tests,
SDK callback checks and real lab menu acceptance on Synchronet, Mystic and native
v10.34. Packages are rechecked from their public revision; rollout results are
recorded separately so package validation is not confused with production status.

SHA256SUMS and the two versioned ZIPs are canonical GitHub Release assets. Verify
checksums before installing, then compare `/linkstatus` with the included build
manifest. Unknown is correct for an older client without version metadata.
