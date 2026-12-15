# Speaking_Machine

**Teaching a computer to speak Spanish more naturally by learning from real audiobooks.**

## What is this project?

Most modern computer voices are built by recording a person for many hours and then cutting and gluing those recordings back together. This project takes a different path, closer to how a musician plays an instrument:

1. **We built an instrument that can produce speech sounds.** It's a program that imitates, with mathematics, how the human throat and mouth produce sound. It is called the **synthesizer** (or "the speaker"). Given precise instructions, it can say any Spanish sentence.
2. **We trained a "musician" that learns how to play that instrument.** A Spanish speaker doesn't pronounce every letter the same way: some sounds are longer, the voice rises and falls, and some words are stressed. This rhythm and melody of speech is called **fluency** (or *prosody*). The musician is a small artificial neural network (a **DNN**, *Deep Neural Network*) that listened to a real person reading a book aloud, and learned which instructions to give the instrument so it sounds more like that person.

```text
  Spanish text  ──►  DNN (the musician)  ──►  instructions  ──►  Synthesizer (the instrument)  ──►  audio
 "El perro..."        learned from real         for every                 rule-based,
                      audiobook recordings      sound                     no recordings inside
```

The two parts are described below: first the instrument, then the musician.

---

# Part 1. The synthesizer (the speaker)

## 1.1 The idea it is based on: how humans make sound

When you speak, two things happen at the same time:

1. **A sound source.** Air from your lungs passes through your vocal cords. When they vibrate (as in "aaa"), they produce a buzzing sound, a fast train of tiny air puffs. When they don't vibrate (as in "sss"), the sound is a hiss of turbulent air.
2. **A filter.** That raw sound then passes through your throat, mouth and lips. Their shape decides which sound comes out. The buzz from your vocal cords is the same for "a" and "i"; what changes is the shape of your mouth.

Scientists call this the **source-filter model** of speech, and the synthesizer copies it directly: it creates a raw source and then passes it through a digital filter that imitates the mouth.

## 1.2 From letters to sounds: phonemes

Written Spanish does not match spoken Spanish one-to-one. The "c" in *casa* sounds like a "k", but in *cena* it sounds like an "s". The "h" is silent, and "ll" is a single sound.

So the first step turns text into **phonemes**: the basic sounds of a language. The program uses **22 Spanish phonemes**:

| Group | Phonemes | Examples |
|---|---|---|
| Vowels | a, e, i, o, u | **a**mor, m**e**sa |
| Nasals (air through the nose) | m, n, ɲ | **m**ano, **n**o, a**ñ**o |
| Liquids, taps and trills | l, ɾ, r, ʝ | **l**una, ca**r**o, **r**ío / pe**rr**o, **ll**ave |
| Stops (air blocked, then released) | p, t, k, b, d, g | **p**ato, **t**ú, **c**asa, **b**oca, **d**edo, **g**ato |
| Fricatives (hissing air) | f, s, x | **f**uego, **s**ol, **j**amón |
| Affricate (stop + hiss) | tʃ | **ch**ico |

The program also finds which syllable of each word is **stressed** (for example *PE-rro*, *ca-MI-no*), because stressed vowels are usually longer, louder and higher in pitch.

Example: *"El perro que corre por el camino"* becomes
`e l p e* r o k e k o* r e p o ɾ e l k a m i* n o` (the `*` marks a stressed vowel).

## 1.3 How the synthesizer is built

The synthesizer creates each sound with a few simple building blocks.

### The voice source (the vocal cords)

For voiced sounds (vowels, m, n, l…), the program generates a regular train of pulses, like a very fast clicking. The number of clicks per second is the **pitch**, measured in Hertz (Hz). A typical male voice is around 100–120 Hz; this speaker's default is 115 Hz. More clicks per second sounds higher; fewer sounds lower.

### The mouth filter (formants)

Every mouth shape makes certain frequencies resonate, the way a bottle "sings" a specific note when you blow over it. These resonances are called **formants**. The first three (F1, F2, F3) are enough to tell the vowels apart:

| Vowel | F1 (Hz) | F2 (Hz) | What the mouth does |
|---|---|---|---|
| a | 700 | 1220 | mouth wide open |
| e | 450 | 1900 | half open, tongue forward |
| i | 280 | 2250 | almost closed, tongue forward |
| o | 500 | 900 | half open, lips rounded |
| u | 320 | 800 | almost closed, lips rounded |

The synthesizer passes the buzz through three digital resonators, one per formant. Each formant also has a **bandwidth** (BW): a narrow bandwidth gives a sharp, clear resonance, a wide one a duller, more muffled one.

### Noise for hissing and explosive sounds

- **Fricatives** (s, f, j) are made with filtered random noise. Each one uses a different frequency range: "s" is a high hiss (4,000–7,800 Hz), "j" a lower one (1,200–3,800 Hz).
- **Stops** (p, t, k, b, d, g) are made of a short silence (the lips or tongue close the air passage) followed by a short burst of noise (the release). For b, d and g, a low hum continues during the silence, because the vocal cords keep vibrating.
- **Trills and taps**: the "rr" of *perro* is made by making the volume pulse 25 times per second; the "r" of *caro* is a short dip in volume.

### Smooth transitions between sounds (coarticulation)

Real speakers don't jump from one mouth position to the next: the mouth glides, and each sound is "colored" by its neighbors. This is called **coarticulation**. Without it, speech sounds like separate letters pasted together.

The synthesizer handles this by gradually moving the formants from one sound toward the next with a smooth curve. How much of each sound is spent gliding is controlled by a number called **coart**, between 0 and 1:

- `coart = 0`: the sound holds its target the whole time, then jumps (very choppy).
- `coart = 1`: the sound is gliding the whole time (very blurred).

The filter settings are updated every millisecond, so the changes stay smooth and don't produce clicks.

## 1.4 The control panel: 10 numbers per sound

This is the key connection between the two parts of the project. For every phoneme, the synthesizer reads exactly **10 numbers** that describe how to pronounce it:

| # | Parameter | Meaning | Rule-based value (example) |
|---|---|---|---|
| 1 | `duration_ms` | How long the sound lasts, in milliseconds | 120 ms for a vowel, 170 ms if stressed |
| 2 | `coart` | How much of the sound is spent gliding into its neighbors (0 to 1) | 0.65 |
| 3 | `f0_hz` | Pitch of the voice, in Hz | 115 Hz (always the same) |
| 4 | `gain` | Loudness | 0.85 for a vowel, 1.0 if stressed |
| 5–6 | `F1_hz`, `BW1_hz` | First formant and its bandwidth | from the vowel table above |
| 7–8 | `F2_hz`, `BW2_hz` | Second formant and its bandwidth | from the vowel table above |
| 9–10 | `F3_hz`, `BW3_hz` | Third formant and its bandwidth | from the vowel table above |

A sentence with 23 phonemes becomes a table of 23 rows × 10 columns. The synthesizer turns that table into audio.

The synthesizer can fill this table on its own, using fixed rules ("every vowel lasts 120 ms, the pitch is always 115 Hz"). That works, but it sounds monotonous: every "a" is identical, and the voice never rises or falls.

**The goal of the DNN is to fill this table the way a real speaker would.**

## 1.5 Files

- `Agent Components/letter_synth.py`: the first version. It pronounces each phoneme separately and pastes them together (no transitions).
- `Agent Components/coart_synth.py`: the full synthesizer described above, with smooth transitions and the 10-number control table.

---

# Part 2. The DNN (the musician)

## 2.1 What a neural network is, briefly

A neural network is a mathematical function with many adjustable "knobs" (called **parameters** or weights). At first the knobs are set randomly and the answers are bad. During **training**, the network is shown many examples together with the correct answer; after each example the knobs are nudged slightly so the answer gets a bit closer to the correct one. After thousands of nudges, the network has learned the pattern.

Here, the network:
- **receives**: the list of phonemes of a sentence, with a few facts about each one;
- **answers**: the 10-number control table for the synthesizer;
- **learns from**: the 10 numbers measured from a real person saying real sentences.

## 2.2 The training data

### Where the recordings come from

The recordings come from **Multilingual LibriSpeech (MLS)**, a free public dataset published by Meta (Facebook) on [OpenSLR (resource 94)](https://www.openslr.org/94/), under a Creative Commons Attribution 4.0 license. It contains thousands of hours of volunteers reading public-domain audiobooks from LibriVox.

To keep things simple and consistent, this project uses **one single voice**:

- **Speaker 8882**, a male narrator;
- **Book 10139**, *La Isla del Tesoro* (*Treasure Island*), a 19th-century Spanish translation;
- **150 sentences**, about **37 minutes** of speech, with their written text.

This repository includes all 2,582 recordings of that book (folder `mls_spanish/`), so the results can be reproduced without downloading the full 53 GB dataset.

### Turning recordings into the 10 numbers

A recording is just a sound wave; the network needs the 10 numbers for each phoneme. These are measured automatically in four steps.

**Step 1: Find where each sound starts and ends (alignment).**
We know the text of each recording, but not *when* each letter is spoken. A pre-trained speech recognition model from Meta (*MMS forced aligner*) listens to the audio and marks the moment each letter is heard.

That model only marks the instant where it "hears" each letter, about 20 ms, not the whole sound. So the program then extends each sound until the next one begins. At word boundaries, it measures the loudness of the audio: if there's real silence (at least 50 ms of near-quiet audio), that silence becomes a **pause**; if not, the words are joined.

> Getting this step wrong breaks everything. An earlier version skipped the extension, so every sound was recorded as lasting 20 ms. The network faithfully learned to say every sound in 20 ms, and the result was an unintelligible half-second of clicks. The notebook now checks that the typical vowel lasts at least 40 ms before training. With the fix, the typical vowel lasts **80 ms**.

**Step 2: Measure the pitch.** A standard pitch-tracking method (*pYIN*) measures the voice pitch every 10 ms. Each phoneme gets the typical (median) pitch of its frames. This speaker's typical pitch is **111.9 Hz**.

**Step 3: Measure the loudness.** The loudness is measured every 10 ms and compared to the speaker's typical loudness during voiced speech. It's then converted to the synthesizer's `gain` scale (between 0.05 and 1.25).

**Step 4: Measure the formants and the coarticulation.** The phonetics program *Praat* estimates F1, F2 and F3 with their bandwidths, using the middle third of each sound, where the mouth is most stable. To estimate `coart`, the program tries 17 values between 0.15 and 0.95, draws the formant glide each one would produce, and keeps the one that best matches the real recording.

### Quality control

Automatic measurements make mistakes. A phoneme is discarded if:
- the aligner was not confident about the sentence (score below 0.25 out of 1), or
- its duration is implausible (shorter than 15 ms or longer than 600 ms).

After this filter, **21,617 phonemes** across the 150 sentences are kept.

### Train and validation split

The sentences are split into two groups:
- **128 training sentences**: the network learns from these;
- **22 validation sentences**: kept hidden from the network, used only to check whether it works on sentences it has never seen.

This split is what tells us whether the network actually *learned* how Spanish is spoken or just *memorized* the training sentences.

## 2.3 The structure of the DNN

### What the network receives

For each phoneme, the network receives:

1. **Which phoneme it is.** Each of the phonemes is turned into a list of 32 numbers (an *embedding*). The network learns these numbers itself, so that similar sounds end up with similar lists.
2. **Five simple facts:**
   - Is it stressed?
   - Is it a vowel?
   - Is it the first sound of its word?
   - Is it the last sound of its word?
   - Where is it in the sentence (0 = beginning, 1 = end)?

### How it processes the sentence: reading in both directions

How a sound is pronounced depends on what came before *and* what comes after. A vowel before a pause is longer; the pitch falls toward the end of a sentence.

The network uses a **bidirectional GRU** (*Gated Recurrent Unit*): a type of network that reads a sequence one element at a time while keeping a running "memory" of what it has seen. "Bidirectional" means two readers: one reads the sentence from left to right, the other from right to left. For each phoneme, their two memories are combined, so the network knows the full context on both sides.

| Component | Setting |
|---|---|
| Phoneme embedding | 32 numbers per phoneme |
| Recurrent layers | 2 bidirectional GRU layers |
| Memory size | 128 numbers per direction |
| Dropout (randomly switching off 10% of the connections during training, so the network can't rely on any single one) | 0.1 |
| Output layer | 10 numbers per phoneme |
| Total adjustable parameters | **428,106** |

The notebook also lets you swap the GRU for other designs (`lstm`, `conv1d`, `mlp`) by changing one setting.

### Turning the output into synthesizer units

The network works best with numbers around 0, not values like "1,500 Hz". So its 10 raw outputs are converted into real units with fixed rules that also keep them in a sensible range:

- **Duration**: converted on a logarithmic scale, so the network thinks in *proportions* ("20% longer") instead of absolute milliseconds. This also guarantees durations are never negative.
- **Coart**: squeezed into the range 0 to 1.
- **Pitch**: expressed in **semitones** (the musical half-steps of a piano) above or below the speaker's typical 111.9 Hz, because our ears hear pitch in ratios, not in Hz.
- **Gain**: forced to be positive.
- **Formants and bandwidths**: scaled around their average values in the training data.

## 2.4 The loss function: how the network is scored

During training, the network needs a single number that says *how wrong it is*. That number is the **loss**: 0 means perfect, and higher means worse. Training is the process of lowering it.

Here the loss compares the network's 10 predicted numbers with the 10 numbers measured from the real recording. It adds up five separate penalties, one per kind of parameter:

| Penalty | What it compares | How the error is measured | Weight |
|---|---|---|---|
| Duration | predicted vs. real length | difference on a logarithmic scale: being 20% too long counts the same for a short "r" as for a long "a" | 1.0 |
| Pitch | predicted vs. real pitch | difference in **semitones** (only on voiced sounds, since unvoiced sounds have no pitch) | 0.25 |
| Gain | predicted vs. real loudness | squared difference | 1.0 |
| Coarticulation | predicted vs. estimated `coart` | squared difference (only where it could be estimated) | 1.0 |
| Formants | predicted vs. real F1–F3 and bandwidths | squared difference, divided by the typical spread of each value, so the formants are on a comparable scale | 0.5 |

The **weight** controls how much each penalty matters in the total. Pitch errors in semitones are naturally larger numbers, so pitch gets a smaller weight to keep it from dominating the others.

In mathematical form:

$$\mathcal{L} = 1.0\,\overline{\left|\log(\hat d+1) - \log(d^*+1)\right|} + 0.25\,\overline{\left|12\log_2\frac{\hat f_0}{f_0^*}\right|} + 1.0\,\overline{(\hat g - g^*)^2} + 1.0\,\overline{(\hat c - c^*)^2} + 0.5\,\overline{\left(\frac{\hat F - F^*}{\sigma_F}\right)^2}$$

where a hat ( $\hat{\ }$ ) means "predicted", a star ( $^*$ ) means "measured from the real recording", and the bar means "averaged over all phonemes".

## 2.5 The training method

The training repeats this loop:

1. Take a small group (**batch**) of 8 training sentences.
2. Let the network predict the control table for each one.
3. Compute the loss.
4. Work out, for every one of the 428,106 knobs, in which direction it should move to lower the loss (*backpropagation*).
5. Move the knobs a small step in that direction, using the **AdamW** optimizer (step size 0.002, with a slight pull of every knob toward 0 to discourage extreme values).
6. Repeat until all 128 training sentences have been used. That's one **epoch**.

The network trains for **40 epochs**. After each one, it is scored on the 22 hidden validation sentences, and the version with the **lowest validation loss** is saved as the final model (`fluency_dnn_stage1.pt`).

## 2.6 Results

### Training curves

![Training and validation loss over 40 epochs](images/training_loss.png)

**Left plot: total loss.**
- The **blue line** (training sentences) falls steadily from 1.99 to 0.73. The network keeps improving on the sentences it is studying.
- The **orange line** (hidden validation sentences) falls from 1.78 to its lowest point, **1.575 at epoch 9**, and then slowly rises to 1.74. The plot's horizontal axis counts epochs from 0, so epoch 9 appears at the mark labeled 8.

When the training line keeps falling while the validation line rises, it means the network stopped learning general rules and started **memorizing** the training sentences. This is called **overfitting**. That's why the version from epoch 9 is the one kept. The main cause is the small amount of data: 128 sentences for 428,106 knobs.

**Right plot: the five penalties on the validation sentences.**
- **Pitch (orange)** is the largest and barely improves: it stays between about **3.2 and 3.6 semitones** of error (3.25 for the kept model). That's roughly the musical distance between "do" and "mi". The network learns a general melody, but not the exact pitch of each sound in unseen sentences. On the training sentences the same error drops to about 1 semitone, another sign of memorization.
- **Formants (purple)** improve slightly, then get worse after about epoch 9.
- **Duration (blue)** stays around 0.25, which means durations are typically off by about 25–30%.
- **Gain (green)** and **coarticulation (red)** have small errors, but partly because their values are small numbers to begin with.

### Testing: the network speaks a new sentence

The trained network was asked to say *"El perro que corre por el camino"* ("The dog running along the road"), a sentence that is not in the book. It predicted the control table and the synthesizer turned it into **1.88 seconds** of audio for its 23 phonemes.

🔊 [Listen to the result (`images/synthesis_test.wav`)](images/synthesis_test.wav)

![Waveform, pitch and formants of the synthesized test sentence](images/synthesis_test.png)

How to read the three panels (time runs left to right):

- **Top, the sound wave.** Each vertical line is one vocal-cord pulse. The tall bursts are loud stressed vowels, the flat gaps are the silences of stops (p, k), and the separate blocks roughly match the words.
- **Middle, the pitch.** The voice now rises and falls (between about 89 and 147 Hz) instead of staying fixed at 115 Hz like the rule-based version. It peaks on the stressed syllables *PE-rro*, *CO-rre* and *ca-MI-no*, as a Spanish speaker would. Note, though, that the line moves in **steps**: each sound holds one pitch and then jumps to the next.
- **Bottom, the formants.** The three resonances glide smoothly from one sound to the next thanks to coarticulation. The dips in F2 (green) match the "o" sounds and the peak near 1.65 s matches the "i" of *camino*.

### What works and what doesn't yet

**Improvements over the rule-based version:**
- Each sound gets its own duration (between 56 and 131 ms in the test sentence) instead of a fixed value.
- The pitch follows the stressed syllables.
- Loudness varies, with stressed vowels louder.

**Why it still sounds robotic:**
- **Stepped pitch.** Real voices glide continuously; here each sound holds a single flat pitch.
- **Buzzy voice source.** A perfect train of clicks has none of the tiny irregularities and breathiness of a real voice.
- **Overfitting.** 150 sentences is too little data, and the network starts memorizing after epoch 9.
- **No learned pauses.** During training the network sees the real pauses, but when speaking a new sentence it gets no pause information, so it says the whole sentence in one breath.

Possible next steps: smoother pitch inside the synthesizer, more sentences from the same speaker, early stopping, and teaching the network to predict where pauses go.

---

## Try it yourself

1. Install [Python 3.10](https://www.python.org/downloads/) and [Jupyter](https://jupyter.org/install).
2. Download or clone this repository.
3. Open `Agent Components/iteration2_stage1_fluency_dnn.ipynb` in Jupyter and choose **Run All**. The first cell installs the libraries it needs.
   - To check that everything works quickly (about 2 minutes), set `SMOKE_TEST = True` in the first code cell. This uses 4 sentences and 2 epochs.
   - The full run (`SMOKE_TEST = False`, 150 sentences, 40 epochs) takes about 40 minutes on a normal computer without a graphics card.
4. Section 7 of the notebook plays the synthesized sentence. To hear a different one, change `TEST_SENTENCE` in that section and run the cell again. Section 8 plays 3 real recordings next to their synthesized versions.

## Credits

- Recordings: *Multilingual LibriSpeech* (Pratap et al., 2020), Meta AI, released under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). See `mls_spanish/LICENSE`.
- Forced alignment: Meta *MMS* forced aligner, via `torchaudio`.
- Formant measurement: *Praat*, via the `praat-parselmouth` Python library.
