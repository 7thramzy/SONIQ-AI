import numpy as np
import pytest

from audio_core.mixing import mix_audio_arrays


def test_mix_sums_stems_and_applies_peak_ceiling_without_mutating_inputs():
    first = np.array([[0.2, 0.2, 0.2]], dtype=np.float64)
    second = np.array([[0.2, 0.0]], dtype=np.float64)
    first_before = first.copy()
    second_before = second.copy()

    mixed = mix_audio_arrays([first, second], [0.0, 0.0], peak_target_dbfs=-1.0)

    assert mixed.shape == (1, 3)
    assert np.max(np.abs(mixed)) == pytest.approx(10 ** (-1 / 20))
    np.testing.assert_array_equal(first, first_before)
    np.testing.assert_array_equal(second, second_before)


def test_mix_converts_mono_to_stereo_and_pads_short_stems():
    mono = np.array([[0.1, 0.1]], dtype=np.float64)
    stereo = np.array([[0.1, 0.1, 0.1], [-0.1, -0.1, -0.1]], dtype=np.float64)
    result = mix_audio_arrays([mono, stereo], [0.0, 0.0], peak_target_dbfs=None)
    assert result.shape == (2, 3)
    np.testing.assert_allclose(result[:, 0], [0.2, 0.0])
    np.testing.assert_allclose(result[:, 2], [0.1, -0.1])


@pytest.mark.parametrize("stems,gains", [
    ([], []),
    ([np.ones(4)], []),
    ([np.ones((3, 4))], [0.0]),
    ([np.array([[np.nan]])], [0.0]),
    ([np.ones(4)], [13.0]),
])
def test_mix_rejects_invalid_inputs(stems, gains):
    with pytest.raises(ValueError):
        mix_audio_arrays(stems, gains)
