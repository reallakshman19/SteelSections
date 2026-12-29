"""Right-handed member axes: global Y vertical; local z horizontal at zero spin."""
import math
import numpy as np


def member_axes(a, b, rotation_deg=0.0):
    """Return 3x3 global-to-local transformation; rows are local unit axes.

    Vertical convention retains +global-Z. Nonvertical convention is compatible
    with a horizontal lateral z and upward local y at zero rotation.
    """
    d = np.asarray(b, dtype=float) - np.asarray(a, dtype=float)
    length = float(np.linalg.norm(d))
    if not math.isfinite(length) or length <= 0:
        raise ValueError("Member axis requires distinct finite endpoints")
    x = d / length
    horizontal = math.hypot(x[0], x[2])
    if horizontal <= 1e-12:
        # Numerically vertical; orthogonalize the seed, even near the pole.
        z = np.array([0., 0., 1.])
        z -= np.dot(z, x) * x
        z /= np.linalg.norm(z)
    else:
        z = np.array([-x[2], 0., x[0]]) / horizontal
    y = np.cross(z, x)
    y /= np.linalg.norm(y)
    z = np.cross(x, y)
    theta = math.radians(rotation_deg)
    c, s = math.cos(theta), math.sin(theta)
    return np.vstack([x, c*y+s*z, -s*y+c*z])


def rust_member_beta(start, end, axes, member_id):
    """Express the prepared local axes relative to Rust's default triad."""
    x = np.asarray(end, dtype=float) - np.asarray(start, dtype=float)
    length = float(np.linalg.norm(x))
    if not math.isfinite(length) or length <= 0:
        raise ValueError(f"Rust frame member {member_id} has zero length")
    x /= length
    horizontal = math.hypot(x[0], x[2])
    if horizontal > 1e-6:
        z0 = np.array([-x[2] / horizontal, 0, x[0] / horizontal])
        y0 = np.cross(z0, x)
    else:
        y0 = np.array([-x[1], x[0], 0]) / math.hypot(x[0], x[1])
        z0 = np.cross(x, y0)
    axes = np.asarray(axes, dtype=float)
    beta = math.atan2(float(axes[1] @ z0), float(axes[1] @ y0))
    c, s = math.cos(beta), math.sin(beta)
    if not np.allclose(axes, [x, c*y0 + s*z0, -s*y0 + c*z0], rtol=0, atol=1e-8):
        raise ValueError(f"Rust frame cannot reproduce the axes of {member_id}")
    return beta
