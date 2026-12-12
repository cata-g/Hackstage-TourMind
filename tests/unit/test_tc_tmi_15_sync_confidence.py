"""TC-TMI-15 · TMI-07: sync confidence = clamp((z - 4) / 8, 0, 1) on synthetic correlation curves with known z."""
import numpy as np
import pytest
from scipy.optimize import brentq

from worker.memory.sync import confidence_from_curve


def curve_with_z(z: float) -> np.ndarray:
    """Gaussian-like noise plus one peak, its height solved so that (max - median) / std == z exactly."""
    base = np.random.default_rng(0).standard_normal(4000)

    def z_of(peak: float) -> float:
        curve = np.append(base, peak)
        return (curve.max() - np.median(curve)) / curve.std() - z

    return np.append(base, brentq(z_of, base.max(), 1e3))


@pytest.mark.parametrize("z,expected", [(4, 0.0), (8, 0.5), (12, 1.0), (16, 1.0)])
def test_tc_tmi_15_confidence_from_known_z(z, expected):
    curve = curve_with_z(z)
    confidence, measured_z = confidence_from_curve(curve)
    assert measured_z == pytest.approx(z, rel=1e-6)
    assert confidence == pytest.approx(expected, abs=1e-6)


def test_flat_or_tiny_curve_has_no_confidence():
    assert confidence_from_curve(np.zeros(100)) == (0.0, 0.0)
    assert confidence_from_curve(np.array([1.0, 2.0])) == (0.0, 0.0)
