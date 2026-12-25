# Score Synth: sound options

December 24, 2026 · Covers `custom_nodes/score_synth` in `parascene-provider-local` (Blue) · Background: `_docs/research/procedural/procedural_to_finished.md` in the `parascene` repo

Score Synth turns an LLM-written score, or a user's ABC, into an MP3. This page covers how the notes become sound: what is built, what was tried, and what is worth trying next.

## Where we stand

| | Status |
|---|---|
| Our own synth, mixer, ABC in and out, MP3 tags | **Built** |
| SoundFont instruments mixed with our synth | **Built.** The LLM names an instrument for each part |
| Choosing a SoundFont | **GeneralUser GS**, bundled in `custom_nodes/score_synth/soundfonts` |
| Humanized timing, loudness and phrasing; real envelopes | **Built.** See `feel.py` |
| Amps, pedals, gestures, written riffs, beats and basslines | **Built.** See `character.py` |
| The menu the LLM picks from | **Built.** See `menu.py`. About 150 named styles, tried with the real LLM on Blue |
| Everything else on this page | Not tried, unless marked |

**Why GeneralUser GS:** it is small, allows commercial music, covers every General MIDI instrument, and is the only bank we have tested. Songs store instrument names, not preset numbers, so another bank can replace it later.

**Samples** are in the `parascene` repo's git-ignored `.output/score_synth_samples/`. `hand_written/` has the songs from `songs/*.json`. `blue_menu/` has songs made on Blue, where the LLM picks from the menu. `new_styles/` has menu demos with fixed plans and placeholder melodies, made without the LLM.

**ABC is the only score format that leaves Score Synth.** Its song JSON stays inside the workflow. The MIDI writer is kept but not connected.

## How a request becomes a song

There are no genre templates. A song is a mix of independent choices, so "goth reggae" is reggae's groove with goth's color.

1. **The LLM chooses.** It writes a feeling, one strange idea and what to leave out, then picks a groove, bass, riffs, colors, character (dark, grit, space, worn), chords, and an energy for each section.
2. **`menu.py` writes the parts** for those choices over the song's own chords. The seed varies kicks, ghost notes and phrase order, so two songs in one style differ.
3. **The user's words outrank the LLM.** Named styles are recognised in the request. The last one named leads the groove; the others add their color. Everyday words such as "house" and "trap" only count when the sentence or the LLM agrees.
4. **The user's tempo, key and ABC always win.**

**Styles** are lines in `GENRES`, matched against the user's own words; the longest name wins. A subgenre can change its groove's tempo, swing, kit and drum patterns without a new menu entry, so it costs nothing in the prompt. Deep house and hard techno are both `four_floor`.

To add a style: add a line to `GENRES`. If it needs a new groove, bass, riff or color, add that to its table and list it in the instructions (node 2 of `score_synth.json`). A test checks that the instructions and the menu match.

`custom_nodes/score_synth/songs/` has hand-written scores for 13 styles. They set the standard for each sound and are not shown to the LLM, because small models copy examples.

## How sources combine

Every source renders its own part from the same notes, then all parts go through one mixer. A song can therefore use SoundFont drums, a synth lead and a sampled orchestra together.

- The mixer levels each part by loudness, compresses it, widens it, and limits the song to about -12 LUFS.
- Matching loudness per part matters most with SoundFonts, because banks and presets vary widely in volume.
- The LLM picks instruments by name from a fixed list. Code maps each name to a preset and understands common variations, so a bad reply cannot pick a missing instrument.

## Synthesis methods

| Method | Good for | Status | Start from |
|---|---|---|---|
| Subtractive (saw, pulse, supersaw) | Leads, pads, bass | **Built** | `synth.py` |
| FM, simple | Bells, electric piano | **Built** | `synth.py` |
| Additive | Plucked strings | **Built** | `synth.py` |
| Distortion and cabinet filter | Rock guitar | **Built** | `synth.py` |
| Noise and sine drums | Acoustic, electronic, lo-fi and chip kits | **Built** | `synth.py` |
| Moving, resonant filters | Acid, synthwave, house | **Next** | Extend `synth.py` |
| Wavetable | Wobble bass, modern EDM | **Next** | [AKWF waveforms](https://github.com/KristofferKarlAxelEkstrand/AKWF-FREE), CC0 |
| Six-operator FM (DX7 style) | 80s keys, brass, basses | **Next** | [music-synthesizer-for-android](https://github.com/google/music-synthesizer-for-android), Apache 2.0; [Dexed](https://github.com/asb2m10/dexed), GPL-3.0; [learnfm](https://github.com/bwhitman/learnfm) |
| Sampled instruments | Orchestra, piano, real drums | **Built** | SoundFonts, below |
| Physical modelling (Karplus-Strong and others) | Realistic plucks, strings, pipes | Later | [Faust](https://github.com/grame-cncm/faust) |
| Granular and time-stretching | Ambient textures | Later | [paulstretch](https://github.com/paulnasca/paulstretch_python), [Csound](https://github.com/csound/csound) |
| Formant | Choir "aahs", robot voices | Later | Csound |
| Neural (DDSP) | Turning one instrument into another | Later | [Magenta DDSP](https://github.com/magenta/ddsp), Apache 2.0 |
| Full software synths | Thousands of ready presets | Later | [Surge XT](https://github.com/surge-synthesizer/surge) through [surgepy](https://pypi.org/project/surgepy/), GPL-3.0; [Vital](https://github.com/mtytel/vital), GPL-3.0 |
| Web Audio | First prototype | **Dropped** | Sounded like chiptune in every style |

"Next" covers the sounds our synth most lacks. Each is a small addition with no new package.

## SoundFonts

### General banks

| Bank | Size | License | Verdict |
|---|---|---|---|
| [GeneralUser GS](https://github.com/mrbumpy409/GeneralUser-GS) ([site](https://schristiancollins.com/generaluser)) | 32 MB | [Own license](https://github.com/mrbumpy409/GeneralUser-GS/blob/main/documentation/LICENSE.txt): commercial music and software allowed. Author cannot vouch for every sample's origin | **In use** |
| [FluidR3 GM](https://archive.org/details/fluidr3-gm-gs) ([Debian](https://packages.debian.org/sid/fluid-soundfont-gm)) | 151 MB | [MIT](https://sources.debian.org/copyright/license/fluidr3mono-gm-soundfont/2.315-7) | **On hold.** Compared December 24, 2026: not better for every instrument, and too large for a normal GitHub commit |
| [MuseScore General](https://src.opensuse.org/rpm/musescore/src/branch/factory/MuseScore_General_License.md) | Not checked | MIT | FluidR3's successor. Compare with it |
| [Arachno](https://www.arachnosoft.com/main/soundfont.php) ([Polyphone](https://www.polyphone.io/en/soundfonts/instrument-sets/255-arachno-soundfont)) | 97 MB download | Personal use, do not distribute | Listen only |
| [Timbres of Heaven](https://midkar.com/soundfonts/) ([Polyphone](https://www.polyphone.io/en/soundfonts/instrument-sets/261-timbres-of-heaven-v3-4-final)) | Not checked | Personal use, do not distribute | Listen only |
| [Crisis GM 3.01](https://www.polyphone.io/en/soundfonts/instrument-sets/259-crisis-general-midi-v3-01) | Multi-part download | Home use. Redistribution needs permission | Listen only |
| [Musyng Kite](https://www.kvraudio.com/forum/viewtopic.php?p=6381337) ([copy](https://musical-artifacts.com/artifacts/1883)) | About 990 MB | Sources conflict: personal use, CC BY-SA and WTFPL are all claimed. [Discussion](https://musescore.org/en/node/36806) | Avoid until settled |
| [SGM-V2.01](https://archive.org/details/SGM-V2.01) ([Polyphone](https://www.polyphone.io/en/soundfonts/instrument-sets/256-sgm-v2-01)) | 247 MB | "Give credit", but a [forum report](https://www.vogons.org/viewtopic.php?p=1364382) says it contains commercial samples | Avoid |
| [OmegaGMGS2](https://musescore.org/en/node/109371) ([archive](https://archive.org/details/OmegaGMGS2)) | 279 MB | Free, no license text. Mostly samples from other banks, according to a commenter | Avoid |
| [JaZMan Pro GM](https://gmsynths.blogspot.com/2014/05/jazman-pro-gm-24-bit-soundfont-review.html) (review) | 159 MB | Commercial, US$69.95 in 2014. Reportedly no longer sold | Skip |

### Genre and synth banks

| Bank | Found | Verdict |
|---|---|---|
| FlameStudios guitars | [Site](https://www.flamestudios.org/free/Soundfonts), [SF2 conversions](https://hedsounds.blogspot.com/2019/07/flamestudios-guitar-soundfonts-in-sf2.html). Reported as GPL | Try for guitar |
| Bread's Distortion Guitar | [Polyphone](https://www.polyphone.io/en/soundfonts/guitars/843-bread-bread-s-distortion-guitar-v2-1). Marked public domain | Try for heavier guitar |
| Vintage Dreams Waves | [v2.0](https://musical-artifacts.com/artifacts/248), marked copyrighted. [New Vintage Dreams](https://musical-artifacts.com/artifacts/9926), marked public domain | Try the new one |
| Trapties | No source found. [Trap-tagged SF2s](https://musical-artifacts.com/artifacts?formats=sf2&tags=trap) have licenses per file | Use the tagged ones, or our own 808 |
| Warbeats | [Site](https://warbeats.com). No terms found | Skip for now |
| Ultimate SoundFont Pack | [SoundPacks](https://soundpacks.com/free-presets/ultimate-soundfont-pack/). No terms found | Avoid |
| Roland Fantom X | [CC BY listing](https://musical-artifacts.com/artifacts/7265), but a [reupload](https://musical-artifacts.com/artifacts/9605) is marked "gray" | Avoid |
| E-mu Proteus | [SFZ set](https://musical-artifacts.com/artifacts/9931), marked copyrighted | Avoid |
| Roland D-50 | [Horn section](https://musical-artifacts.com/artifacts/4255), marked "gray" | Avoid |
| Korg M1 | [Piano dump](https://musical-artifacts.com/artifacts/10561), marked "gray". [VCSL M1](https://musical-artifacts.com/artifacts/10190), marked public domain | Try VCSL M1 |
| Yamaha DX7 | [SF2](https://musical-artifacts.com/artifacts/10087), non-commercial | Synthesize it: six-operator FM |
| Juno-106, Jupiter-8, OB-X, Virus, MS2000 | No clear bank of the exact models. Nearest: [Juno-DS](https://musical-artifacts.com/artifacts/10305), [Jupiter-6](https://musical-artifacts.com/artifacts/9319) and [Virus TI supersaw](https://musical-artifacts.com/artifacts/8146), all marked copyrighted; [OB-8 as a Surge XT preset](https://musical-artifacts.com/artifacts/9702), public domain | Synthesize them: our filters, or Surge XT |
| Serum, Massive | Sampled from commercial synths | Avoid. Use wavetables |
| Chrono Trigger, Final Fantasy VI and VII, Secret of Mana, Touhou | Game rips, or no source found | Avoid. Get the style from presets |

Licenses on Musical Artifacts are chosen by the uploader, so treat them as claims.

### Better-licensed samples

These were not on the original list, but have the safest terms.

| Set | License | Good for |
|---|---|---|
| [VSCO 2 Community Edition](https://versilian-studios.com/vsco-community/) ([GitHub](https://github.com/sgossner/VSCO-2-CE)) | CC0 | Orchestra |
| [VCSL](https://github.com/sgossner/VCSL) | CC0 | Wide range of acoustic instruments, SFZ |
| [FreePats](https://freepats.zenvoid.org/) | Per bank, CC0 preferred | Single instruments, SF2 and SFZ |
| [LibreArachno Calliope](https://musical-artifacts.com/artifacts/8890) | Marked public domain | Not checked beyond its listing |
| [Legowelt samples](https://legowelt.org/samples/) | Free WAVs, terms not checked | Jupiter-8 and DX7 sounds |

More to browse: [Polyphone](https://www.polyphone.io/en/soundfonts), [Musical Artifacts](https://musical-artifacts.com/artifacts?formats=sf2).

## Players

| Player | Plays | License | Notes |
|---|---|---|---|
| Our own, `sf2.py` | SF2 | Ours | **In use.** Needs only numpy and scipy, so it works with any Python version |
| [tinysoundfont](https://github.com/nwhitehead/tinysoundfont-pybind) | SF2 | MIT | **Tried.** Under 4 s per song. Windows builds stop at Python 3.12. Install with `--no-deps` to skip PyAudio |
| [FluidSynth](https://github.com/FluidSynth/fluidsynth) with [pyfluidsynth](https://github.com/nwhitehead/pyfluidsynth) | SF2 | LGPL-2.1 | Fuller SF2 support. Needs a separate Windows library |
| [sfizz](https://github.com/sfztools/sfizz) | SFZ | BSD-2-Clause | Needed for VCSL's SFZ files |
| [DawDreamer](https://github.com/DBraun/DawDreamer) | VST instruments, Faust | GPL-3.0 | Would host Surge XT or Vital |
| [pedalboard](https://github.com/spotify/pedalboard) | VST3, effects | GPL-3.0 | Also useful for reverb and other effects |

The reader was checked against tinysoundfont, which installs on Windows only up to Python 3.12.

## Style presets

The LLM's instructions include instrument sets like these, by genre.

| Style | SoundFont parts | Our synth |
|---|---|---|
| Anime rock | Drums, bass, choir or strings | Guitar, lead, arpeggio |
| JRPG orchestral | Everything: flute, oboe, harp, brass, strings, orchestral drums | None |
| Lo-fi | Drums, electric piano, bass, vibraphone | Pad, arpeggio |
| Synthwave | Drums, optional | Everything else, with moving filters |
| EDM and dubstep | None | Wavetable bass, supersaw, drums |
| Trap | Bells, strings, brass | 808 bass, drums |
| City pop and 80s | Bass, brass, drums | DX7-style keys |
| Chiptune | None | Everything |

## Finishing with a model

The other route to realism is to send our result to a music model: ABC to YuE2, or the finished mix to an ACE-Step 1.5 cover. Neither has been tried with Score Synth. Details are in the Music section of `procedural_to_finished.md` in the `parascene` repo.

## Suggested order

1. Run Score Synth on Blue as it is. The LLM's songwriting is the biggest unknown, and better instruments will not fix weak songs.
2. Check how well the LLM picks instruments, across a range of genres.
3. Add moving filters, wavetable bass and six-operator FM.
4. Decide whether users need to choose instruments in the form, beyond asking in the prompt.
5. Consider VSCO 2 for orchestra, then Surge XT, if quality still falls short.

## Open questions

- Should any bank be personal-use only? If Parascene's output is commercial, those are out.

**Link check, December 24, 2026:** MuseScore, Musical Artifacts, VOGONS, openSUSE, midkar.com and Legowelt block automated checks. Those links and what is said about them come from search results or the site's own index, so open them by hand. All other links load. Licenses are as stated by each source, not legal advice.
