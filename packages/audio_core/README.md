# SONIQ Audio Core

A reusable, UI- and MCP-independent component package. Workers call the stable `AudioAnalyzer` contract; analysis backends are replaceable adapters. The first adapter uses librosa on CPU.

## Current capabilities
- Decoded duration, sample rate and channel count
- Estimated tempo and a heuristic confidence indicator
- RMS, peak, spectral centroid, spectral rolloff and zero-crossing rate
- Continuous F0 estimates from a bounded initial segment (not snapped to equal temperament)

Not included yet: maqam classification, vocal/instrument separation, singing alignment, effects, mixing, mastering or export. F0 is an estimate and needs validation on real Arabic singing, especially melisma, polyphony and ornamentation.
