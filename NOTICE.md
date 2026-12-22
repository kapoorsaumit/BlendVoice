# BlendVoice NOTICE

**BlendVoice** (this repository) is a fork of **Freefall**, which is distributed
under the MIT License. This file records the required attribution and the
pinned dependency.

## Freefall (upstream)

- Project: Freefall — an open AI assistant for screen + voice automation.
- Repository: https://github.com/walidboulanouar/freefall (formerly under this
  name; see the pinned commit record below).
- License: MIT.
- Pinned commit (checked out as the fork base on 2026-12-18):
  `67d375713405aab12cea4bc5eadab121d822af71`
- Upstream source files are kept in this repository for auditability
  (`app/`, `clients/`, `docs/`, `packaging/`, `protocol/`, `scripts/`,
  `src/freefall/`, `tests/`, `.github/`) together with the upstream `LICENSE`.
- Upstream branches and history remain available through the `upstream` git
  remote.

## Copyright notice

Portions of this software are derived from Freefall:

```
Copyright (c) 2026 Freefall authors

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

The upstream `LICENSE` file is preserved unmodified at the repository root for
reference. BlendVoice's own additions are covered by the same MIT licence
(deeper original contributions are marked in the source headers where helpful).

## Third-party notices

- DeepSeek V4.1 Flash / `deepseek-flash` — used through the DeepSeek API
  (https://api.deepseek.com). BlendVoice is not affiliated with DeepSeek.
- faster-whisper, sounddevice, mss, httpx, Pillow, numpy, psutil, pywin32 —
  MIT/BSD/Apache licensed dependencies used at runtime (see `requirements.txt`).
- Blender 2.79 (https://www.blender.org) — the application BlendVoice operates.