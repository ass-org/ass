# CHANGELOG

## v0.5.0

First compilable thing, mostly advanced Hello World.

## Real project init

On 2026-11-28, I decided to start to codesign my commits, starting again from empty git repositories, hoping that attempt is the definitive one.

My initial thought is to commit everything by hand, with a human-acceptable git history, using a fair amount of the AI assisted mockup, but with systematic human-only review, criticism and improvements. The AI assisted mockup is above 40k SLOC (Single Lines Of Codes), including 8k for the UI.

In the mockup I use tags from v0.1.0 to v0.4.4, so I will start the real project with v0.5.0.
I may use AI to make patch releases of the AI mockup, keeping it in v0.4.x.

## Prior work

### 2026-11-04 to 2026-11-28

I, ludolpif, with Antigrativy CLI and Gemini 3.5 then 4 models, produced a mockup of a SDL3/ImGui/FLECS based streaming software, named ASS (Advanced Streaming Software) to a fairly capable tech-demo, successfully streamed few minutes of content of twitch.tv.

```sh
# With tools from Debian 13.8
ssh-keygen -Y sign -f id_ed25519_codesign_ass -n file git-ass-ai-assisted-mockup-2026-11-28.tar.zst
cat id_ed25519_codesign_ass.pub git-ass-ai-assisted-mockup-2026-11-28.tar.zst.sig
```
```
ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIK5cFKUQApGxLyyWv0x0bR6i127CdB7L4rCwEaVX80zk ludolpif@ass-project.org
-----BEGIN SSH SIGNATURE-----
U1NIU0lHAAAAAQAAADMAAAALc3NoLWVkMjU1MTkAAAAgrlwUpRACkbEvLJa/THRtHqLXbs
J0HsvisLARpVfzTOQAAAAEZmlsZQAAAAAAAAAGc2hhNTEyAAAAUwAAAAtzc2gtZWQyNTUx
OQAAAEB8Vr1TsuCmxeZ/6YH11e0SwtHiiO1iAK9NGD9OM95rZDBq1LpI35CUWODzks4l6Z
9lQMDg7hoG1+Fy5ZQPyO0E
-----END SSH SIGNATURE-----
```

If, for legal reasons, someone has to inspect the amount of work I and the AI have produced, I keep a private archive with the full logs and interactions with Antigravity CLI. It's my ~/.gemini/antigravity-cli entire folder, OAuth token removed, I am unsure about other copies of security tokens in there.

```sh
# With tools from Debian 13.8
ssh-keygen -Y sign -f id_ed25519_codesign_ass -n file dot-gemini-ass-agy-2026-11-28.tar.zst
cat id_ed25519_codesign_ass.pub dot-gemini-ass-agy-2026-11-28.tar.zst.sig
```
```
ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIK5cFKUQApGxLyyWv0x0bR6i127CdB7L4rCwEaVX80zk ludolpif@ass-project.org
-----BEGIN SSH SIGNATURE-----
U1NIU0lHAAAAAQAAADMAAAALc3NoLWVkMjU1MTkAAAAgrlwUpRACkbEvLJa/THRtHqLXbs
J0HsvisLARpVfzTOQAAAAEZmlsZQAAAAAAAAAGc2hhNTEyAAAAUwAAAAtzc2gtZWQyNTUx
OQAAAEDa6xtMiCZFYrnnF2RrrkmtPYX9c5cohBGdaDIc/idC1Wkhro04r1AILTLGMS61g+
hjfA17C4/vOOqOJKVDE+gP
-----END SSH SIGNATURE-----
```

### 2025-12-26 to 2026-04-26

I, ludolpif, wrote by hand a fairly incomplete attempt of a SDL3/ImGui/FLECS based streaming software.
I occasionnaly have asked AI on the web to show me snippets of code to understand how I can acheive a few subgoals like inter-process VRAM Zero-copy / DMABUF, build systems.
It used to be publicly available at https://github.com/ludolpif/llss (and llss-builddep).

```sh
# With tools from Debian 13.8
mkdir llss
cd llss
git clone --bare https://github.com/ludolpif/llss.git
git clone --bare https://github.com/ludolpif/llss-build-dep.git
tar c . | zstd -13 -M0 -o ../git-llss-2026-04-26.tar.zst
cd ..
rm -fr llss

ssh-keygen -Y sign -f id_ed25519_codesign_ass -n file git-llss-2026-04-26.tar.zst
cat id_ed25519_codesign_ass.pub git-llss-2026-04-26.tar.zst.sig
```
```
ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIK5cFKUQApGxLyyWv0x0bR6i127CdB7L4rCwEaVX80zk ludolpif@ass-project.org
-----BEGIN SSH SIGNATURE-----
U1NIU0lHAAAAAQAAADMAAAALc3NoLWVkMjU1MTkAAAAgrlwUpRACkbEvLJa/THRtHqLXbs
J0HsvisLARpVfzTOQAAAAEZmlsZQAAAAAAAAAGc2hhNTEyAAAAUwAAAAtzc2gtZWQyNTUx
OQAAAEA8ewe/tVCigw9DCVqGvunZ0BkNJdfyYe8w+Rzl0StZx5bKsp8OIw+oWtqum8BOuR
m8ONgKyD0UpFTBtO3OyHcD
-----END SSH SIGNATURE-----
```
