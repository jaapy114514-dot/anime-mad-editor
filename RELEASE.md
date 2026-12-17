# Anime MAD Editor 1.6.0

Built on 1.5.3. Preserve your old installation and project files. Copy the inner Skill folder into the local skills directory, then start a fresh chat. No new runtime dependency, remote lookup, model, AI generation or interpolation is required.

- [Phrase design](skills/anime-mad-editor/references/phrase_design.md) covers lyric placement, typography, shot endings and musical accents. Reference videos are not bundled.
- Use [`--keep-ranges`](skills/anime-mad-editor/references/editing_engine.md) when planning. One clip covers the requested interval at normal speed. Select a reviewed shot by number when needed. Inspect `review_keep` on the rendered timeline for changes inside the source. Empty results never guarantee a continuous take.
- [Lyric review](skills/anime-mad-editor/references/kinetic_lyrics.md) reports missing backgrounds, timing uncertainty and conflicting bottom placement. Review the final render at playback speed.
- Existing plans remain supported. New protected clips skip automatic edge cleanup and use cache revision 160. Regular clips retain revision 153. Archive the software and footage for exact legacy reproductions.

See [local setup](README.md) and [regression checks](docs/checks.md).
