# External requirements and rights

Original Eternal Link source, documentation and test doubles: MIT, see LICENSE.

The official MajorBBS v10 module SDK is obtained separately from
https://github.com/TheMajorBBS/MBBS-v10-module-SDK . The inspected revision is
fa5c3a0b4d202568e5757ff4e524713a1cbf2960. Its custom license permits distribution
of derived source/modules but prohibits redistribution of its compiled .LIB
files. **No SDK headers, libraries, sample databases or vendor runtime/BBS files
are included.** Consult the SDK's own LICENSE and retain vendor notices if using
its samples. The original callback test doubles here are not SDK headers.

MajorBBS itself requires an appropriate license obtained separately. This release
is a native v10 Win32 x86 module, not a replacement BBS or DOS emulator module.
Windows, .NET, the Visual C++ runtime, Visual Studio tools, Synchronet, Mystic,
Python, OpenSSL and cryptography are external requirements under their own terms.
No vendor installer, activation code, private board data, third-party ANSI artwork
or proprietary font is redistributed. The Python cryptography dependency is
needed only for the optional encrypted public-room archive; install it separately.
