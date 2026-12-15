# How the PrismBurn harness works

The harness is the software that takes a drawing through calibration, encoding, recording and optional readback. The physical setup is a Mac, a stock USB Blu-ray writer, blank discs from one pack, a phone camera and a small white light.

## A worked example

The [Twin Signals artwork](daft-punk.png) places the two helmets on opposite sides of the disc. Here is the image reconstructed from the encoded sectors for that job.

<img src="daft-punk-reconstruction.png" width="460" alt="Daft Punk fan artwork reconstructed from the raw disc image, with both helmets, the pyramid and lettering visible">

The [LED simulation](daft-punk-led.png) shows what a single light might reveal at one angle. The reconstruction shows all sectors together. Neither image is a camera photograph.

Our original experimental job used a coarse fit and native image resolution. It covered 12,219,392 sectors starting at LBA 0. The drive confirmed finalization and we skipped readback. The public studio requires a measured profile for artwork. Recalibrate your own pack before building this design. Expect a different image hash if the geometry or settings change.

## Why start with rings?

A circle looks the same after any rotation. That makes rings a useful test of colour even when we do not yet know exactly where each turn of the recording spiral lands.

First Light writes eight bands, each about 0.6 mm wide, from roughly 24 to 28.8 mm radius. From the hub outward, look for red, green, blue, a dark gap, cyan, magenta, yellow and white. With a single light you may see just two bright sectors at once. Sweep the light to reveal the rest.

[View the simulated reconstruction](first-light.png). The file shows every sector together.

## Why photograph a second disc?

For a recognisable picture, each recorded mark must also land at the right angle. Our reference design has one bright half and one dark half. Even a small error in the assumed track spacing can make the straight dividing line wrap around the disc many times.

In this example, an offline fit to a real photograph estimated **32.5 turns** of drift across the full recording area. The five reference marks still had 6.7° RMS error, so we kept the fit marked **coarse**. The estimate belongs to this particular reference and pack.

1. Photograph the complete data side head-on in broad, even light. Keep the rim distinct from the background and avoid glare. Use a JPEG, PNG or WebP with the disc ideally at least 3,000 pixels across.
2. Select the exact reference job you burned. Choose **Measure photo**, mark three points far apart on the rim, check the hub and outer guides, then choose **Fit spiral**.
3. Check that the measured trace and fit follow each other through the wraps. If the fit is coarse, use **New reference** to refine it on fresh media. For detailed work, confirm a nearly straight boundary on a new reference.
4. Save the profile with a batch label. The studio requires a measured profile for artwork. A profile from a different pack can put the drawing out of alignment.

## What happens between the picture and the disc?

| Step | What it does | Where to look |
| --- | --- | --- |
| Design | Places a still picture on the recording area and models the light | `web/`, `holodisx/spectrum.py` |
| Measure | Samples the reference photo and fits the spiral geometry | `web/scan.js`, `holodisx/calibrate.py` |
| Encode | Builds the targets or maps calibrated artwork to raw user sectors with RayInk | `holodisx/encoder.py`, `vendor/rayink/` |
| Simulate | Reconstructs the encoded image and samples every 64th cluster across 16 drive models | `holodisx/encoder.py` |
| Record | Checks SHA-256, blank media and user confirmation, writes from LBA 0 in 64 KiB units and finalizes | `holodisx/record.py`, `holodisx/drive.py`, `native/mac.c` |
| Read back | If selected, compares every written sector with the local image | `holodisx/drive.py`, `tests/test_writer.py` |

The recorder requests 4× speed where supported. Copying the image into a Finder data disc would put a filesystem around it and shift the intended sector positions.

## Choosing readback

After checking the image and blank disc, the recorder asks `Read back the disc after writing? [Y/n]`. Press Return for a full comparison or type `n` to skip it for this disc. Use full readback for the first disc from a new batch. The recorder always asks for the separate `BURN` confirmation before it writes. An empty confirmation cancels.

Both choices keep the image checksum, blank-media checks and finalization. A skipped comparison produces a `burn-*.json` receipt and the status **Finalized · No readback**. A successful comparison produces a `readback-*.json` receipt. Keep the complete job directory, including the large image, if you want to verify it later.

You can preselect the comparison in Terminal. Choose one of these commands. Both still require an interactive confirmation.

```sh
/usr/bin/caffeinate -im .venv/bin/python -m holodisx.record burn --readback
/usr/bin/caffeinate -im .venv/bin/python -m holodisx.record burn --skip-readback
```

## Reading the evidence

**Simulated** means the generated image passed the software checks. **Finalized** means the drive reported that it closed the disc. **Readback passed** means every compared byte matched the local image. **Optical alignment** needs a separate view or photograph of the disc under suitable light.

See the [five recorded outcomes](results.json). If a write fails, save the last reported sector and error. Do not try to resume that disc. If only readback failed after successful finalization, keep the original image and retry the comparison with the matching disc.

For an individual job, replace `RUN_ID` with the actual folder name under `runs/`. The first command checks the local image alone. The second requires the matching finalized disc.

```sh
.venv/bin/python -m holodisx.record check RUN_ID
.venv/bin/python -m holodisx.record readback RUN_ID
```

## Troubleshooting

- **Drive missing or busy.** Connect one optical writer directly, dismiss Finder’s blank-disc prompt, close other recording apps and check `drutil list`. A USB drive may report its internal model.
- **Unexpected capacity or layout.** Use blank, unformatted, single-layer BD-R in sequential mode, with 12,219,392 sectors of 2,048 bytes and a writable start of zero. BD-RE, random recording mode, dual layers and alternative spare areas are unsupported. LTH media are untested.
- **Colour missing after readback.** Look straight at the data side in a dim room. Start with a small white light 30 cm above the disc and 22.5 cm to one side. Sweep the light slowly. A readback match cannot confirm diffraction efficiency or alignment.
- **Photo fit looks wrong.** Retake a head-on photograph. Avoid mirrored photos and glare. A low error can still hide missed turns. The studio treats a fit above 2° RMS as coarse. Use a fresh reference to check the result.
- **Importing a profile.** Choose **Import profile** for a matching [DiscImageStudio preset](https://github.com/JiaFeiMiao-K-Cat/DiscImageStudio/blob/main/docs/CALIBRATION.en.md). The JSON needs `innerRadiusMm`, `outerRadiusMm` and `totalSectors`. Optional fields are `pitchLinear`, `pitchQuadratic` and `pitchCubic`. The photo fitter holds those pitch terms fixed while adjusting the two radii.
- **Resuming work.** The studio stores its active profile in `runs/profile.json`. Use **Save profile** before replacing it. Keep each complete run folder together. Do not copy a raw image into a Finder data disc.

## Tests and design references

Run these from the project root after setup. The tests use simulated media and temporary files. The LED table is generated from the RayInk spectral model and shared by the browser demo and Mac studio.

```sh
make test
PYTHONPATH=vendor/rayink .venv/bin/python -m pytest vendor/rayink/tests -q
.venv/bin/python -m holodisx.spectrum
```

See the [RayInk recording guide](https://github.com/r-value/RayInk/blob/2f34ebaf55f4d44586e92fae83122f74637ac027/docs/burning-guide.md) and [Apple MMC interface](https://developer.apple.com/documentation/iokit/mmcdeviceinterface) for the underlying recording model.
