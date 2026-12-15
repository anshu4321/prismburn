<p align="center">
  <a href="https://anshu4321.github.io/prismburn/"><img src="docs/prismburn.svg" width="100%" alt="PrismBurn · Diffraction art on Blu-ray"></a>
</p>

<p align="center">
  <strong>Turn a picture into a pattern of light on a real Blu-ray disc.</strong><br>
  <a href="https://anshu4321.github.io/prismburn/"><strong>Try the simulator</strong></a> &nbsp; · &nbsp;
  <a href="https://github.com/anshu4321/prismburn/releases/latest"><strong>Get the Mac source</strong></a> &nbsp; · &nbsp;
  <a href="#make-a-disc">Make a disc</a> &nbsp; · &nbsp;
  <a href="docs/harness.md">Explore the harness</a>
</p>

<p align="center">
  <a href="https://anshu4321.github.io/prismburn/?view=artwork"><img src="docs/daft-punk.png" width="32%" alt="Original Twin Signals artwork with both helmets, pyramid and lettering"></a>
  <a href="https://anshu4321.github.io/prismburn/?sector=0"><img src="docs/daft-punk-led.png" width="32%" alt="Simulated horizontal bright sectors reveal both helmets"></a>
  <a href="https://anshu4321.github.io/prismburn/?sector=90"><img src="docs/daft-punk-90.png" width="32%" alt="Simulated vertical bright sectors reveal the pyramid and lettering"></a>
</p>

<p align="center">
  <a href="https://anshu4321.github.io/prismburn/?view=artwork">Original artwork</a> &nbsp; → &nbsp;
  <a href="https://anshu4321.github.io/prismburn/?sector=0">0° · Helmets</a> &nbsp; → &nbsp;
  <a href="https://anshu4321.github.io/prismburn/?sector=90">90° · Pyramid</a>
</p>

**Click any image, then drag around the disc.** The two light views simulate the same still design, *Twin Signals*, under a white LED. The bright regions rotate with the light. The artwork stays put.

PrismBurn is an experimental Mac studio for making colour prints on the **data side** of a blank 25 GB BD-R. It uses a standard Blu-ray writer. The browser demo lets you try the optics on your own image without installing anything.

| I want to… | Start here |
| --- | --- |
| See my picture under a moving light | [Browser simulator](https://anshu4321.github.io/prismburn/) · Images stay in your browser |
| Prepare and check a disc image without a writer | [Mac studio](#try-the-mac-studio-without-a-drive) · Build from source |
| Calibrate a pack and write a real disc | [First burn](#make-a-disc) · Mac, writer, phone camera and fresh BD-Rs |
| See what actually worked on the bench | [Five recorded attempts](#what-we-tested) · Includes a failed write |

## What makes PrismBurn different?

You can follow one picture all the way from the input pixels to the bytes on a disc. For *Twin Signals*, compare the [original PNG](docs/daft-punk.png), [reconstruction from encoded sectors](docs/daft-punk-reconstruction.png) and [recording result](docs/results.json). The drive finalized that disc. We skipped its optional byte comparison, so its status is **finalized**.

- **Measure your own pack.** An eight-band test checks colour first. A second, half-bright disc reveals how far the spiral drifts. Fit a phone photo and save the geometry for the pack.
- **Inspect the result before spending a disc.** Reconstruct the design from the generated data. The verifier also samples every 64th cluster across 16 simulated drive models.
- **Keep the evidence.** Each job has a manifest, image checksum and simulation report. Choose a byte comparison at burn time or verify later. A photo under a moving light tells you how closely the visible picture matches the design.

### PrismBurn, RayInk and HoloDisc

| Project | Where it fits |
| --- | --- |
| **PrismBurn** | Our Mac workflow for still colour art on 25 GB BD-R. It connects the browser preview, photo calibration, encoding, native recording and per-disc results. |
| **[RayInk](https://github.com/r-value/RayInk/tree/2f34ebaf55f4d44586e92fae83122f74637ac027)** | The open-source engine we bundle. Its CPU encoder calculates the data patterns and its verifier models the recorded marks. |
| **[HoloDisc](https://github.com/blosmo/holodisc)** | Cosmo Scharf’s separate project. Explore it for [multi-view 3D, DVD support and queued printing](https://github.com/blosmo/holodisc#readme). |

PrismBurn and HoloDisc are independent projects. PrismBurn v0.2 records one still image per disc. Changing which parts catch the light is different from encoding separate perspectives for each eye.

## How it works

Think of the rainbow you see when you tilt a shiny disc. The spacing of tiny marks along the spiral determines which colours reach your eye. This is **diffraction**.

1. **Place the image.** Map it onto the spiral between the hub and the rim. The calibration photo tells us where the recorded details will land.
2. **Choose the bytes.** The drive transforms every byte before writing. RayInk works backwards to find input data that produces the desired repeating marks. Tiny patches of red, green, blue and dark patterns mix into the picture.
3. **Simulate and write.** Check the design reconstructed from the raw data. After your confirmation, a separate recorder writes from the first user sector and closes the disc.
4. **Move the light.** The track curves around the disc. At a given angle, two opposite regions tend to direct light toward you. Sweep the light to see the rest.

[Follow a real job through the code](docs/harness.md#what-happens-between-the-picture-and-the-disc) · [Inspect the example’s recording data](docs/harness.md#a-worked-example)

## Try the Mac studio without a drive

Install the Apple command line tools, [uv](https://docs.astral.sh/uv/) and [Rust with Cargo](https://rustup.rs/). Setup uses Python 3.12, compiles the native components and runs the tests. Node is optional for the camera sampling test.

```sh
git clone https://github.com/anshu4321/prismburn.git
cd prismburn
./Setup.command
./PrismBurn.command
```

Keep Terminal open. The studio runs locally on your Mac. Start with **Daft Punk · Twin Signals** or import a PNG, JPEG or WebP. Switch between **Layout** and **LED view**. Use **Optical proof** for a predicted colour sheet.

<details>
<summary><strong>See the Mac studio and run a practice job</strong></summary>

![The Mac studio with Twin Signals, layout controls and calibration tools](docs/studio.png)

Open **Calibration → Build ring test**, then inspect the reconstruction under **Disc images**. This tests encoding and simulation without touching the writer. Allow **4.3 GB** free for this test or **27.1 GB** per full image.

</details>

## Make a disc

| Part | What to use |
| --- | --- |
| Writer | A USB Blu-ray writer. We targeted the [Verbatim 43888](https://www.verbatim-europe.com/en/product/43888). Our drive identified itself as HL-DT-ST BU40N with firmware 1.05. |
| Media | Fresh, unformatted, single-layer 25 GB BD-Rs in sequential mode from one pack. [Verbatim DataLife 43838](https://www.verbatim-europe.com/en/product/43838?country=IN) is the reference pack. The recorder checks the layout. |
| Calibration and viewing | A phone camera, a contrasting background and a small white LED |

> [!IMPORTANT]
> Plan for at least three write-once discs. Even the small test consumes a blank. Each disc contains raw artwork data without a mountable filesystem. If Finder offers to initialize it, choose **Ignore**.

1. **First Light.** Build the ring test, insert a blank and click **Check writer**. Open **Burn.command** and select **First light**. The recorder checks the image checksum and blank media.
2. **Choose readback.** At `Read back the disc after writing? [Y/n]`, press Return for a full comparison or enter `n` to skip it. Check the writer name and size. Only the separate `BURN` confirmation starts the write. Keep the Mac powered and connected through finalization and any readback.
3. **Look for colour.** View the data side head-on under a small light about 37° from perpendicular. Rotate the disc slowly and look for [eight bands](docs/first-light.png) near the hub.
4. **Measure the spiral.** Choose **Build reference** and burn a second disc. Photograph it head-on, select its job, then choose **Measure photo**. Mark three rim points and choose **Fit spiral**. A coarse fit needs another reference.
5. **Print your design.** Save a measured profile, choose the artwork and click **Build disc image**. Inspect the simulation before opening **Burn.command** with a fresh disc.

[Photo guide](docs/harness.md#why-photograph-a-second-disc) · [Verify a disc later](docs/harness.md#choosing-readback) · [Troubleshooting](docs/harness.md#troubleshooting)

## What we tested

These are the first five attempts on one BU40N. They show why we track finalization, readback and optical appearance separately.

| Job | Write | Byte comparison |
| --- | --- | --- |
| First Light · colour rings | Finalized | Passed |
| Full spiral reference | Finalized | Passed |
| First artwork | Finalized | Skipped |
| Daft Punk · Twin Signals | Finalized | Skipped |
| Third artwork | Failed before finalization | Unavailable |

The [recording summary](docs/results.json) includes the image hashes for the verified jobs and the first failed sector of the interrupted write. The artwork views above are simulations. The *Twin Signals* experiment used a coarse fit. The studio now requires a measured profile for artwork.

**Tried a different writer or pack?** [Share a drive report](https://github.com/anshu4321/prismburn/issues/new?template=drive-report.yml). A failed attempt is useful too.

## Contributing and credits

See the [contributor guide](CONTRIBUTING.md) for the project map, offline tests and a local preview server. PrismBurn was previously called Holodisx. Existing jobs and profiles still work.

[PrismBurn code](LICENSE) · MIT. The bundled [RayInk source](vendor/rayink/UPSTREAM) carries its own [MIT notice](vendor/rayink/LICENSE). The studio can import matching [DiscImageStudio](https://github.com/JiaFeiMiao-K-Cat/DiscImageStudio) calibration presets.

The artwork is separate from the code license. *Twin Signals* is unofficial Daft Punk fan artwork made with ImageGen for this experiment. No affiliation or endorsement is implied.
