"""Approximate apparent Forel-Ule colour of an sRGB water-surface photograph.

Reference hue angles use equal-energy white (Novoa et al., 2013, table 6).
An ordinary phone photograph lacks an illumination/glint reference measurement.
"""
import numpy as np

FU_ANGLES = np.array([229.45,224.79,217.12,203.09,178.91,147.64,118.289,
                      99.75,88.37,78.25,71.08,65.06,59.56,53.64,47.89,
                      42.18,37.23,32.63,28.38,24.30,20.98])
# Adapt linear sRGB (D65) to equal-energy XYZ before comparing hue angles.
_RGB_TO_XYZ = np.array([[.4124564,.3575761,.1804375],[.2126729,.7151522,.0721750],
                        [.0193339,.1191920,.9503041]])
_BRADFORD = np.array([[.8951,.2664,-.1614],[-.7502,1.7135,.0367],[.0389,-.0685,1.0296]])
_D65 = _RGB_TO_XYZ.sum(axis=1)
_ADAPT = np.linalg.solve(_BRADFORD, np.diag((_BRADFORD @ np.ones(3)) / (_BRADFORD @ _D65)) @ _BRADFORD)
_TO_EQUAL_XYZ = _ADAPT @ _RGB_TO_XYZ


def get_fu_color_name(index):
    return ("Blue" if index <= 4 else "Blue-green" if index <= 6 else
              "Green to yellow-green" if index <= 10 else "Yellow to brown" if index <= 16 else "Brown")


# Lake-balanced median hue residual fitted on the 2026-12-01 EyeOnWater cohort.
FIELD_HUE_OFFSET = -5.37825


def apparent_colour(rgb, *, hue_offset=FIELD_HUE_OFFSET):
    """Estimate hue from usable pixels in the centre crop. Abstain on mixed views."""
    sample = rgb[::max(1, rgb.shape[0] // 128), ::max(1, rgb.shape[1] // 128)].reshape(-1, 3)
    values = sample.astype(float) / 255
    linear = np.where(values <= .04045, values / 12.92, ((values + .055) / 1.055) ** 2.4)
    xyz = linear @ _TO_EQUAL_XYZ.T
    xy = xyz[:, :2] / np.maximum(xyz.sum(axis=1, keepdims=True), 1e-12) - 1/3
    hue = np.degrees(np.arctan2(xy[:, 1], xy[:, 0])) % 360
    valid = ((sample.max(axis=1) > 20) & (sample.max(axis=1) < 250)
             & (np.linalg.norm(xy, axis=1) > .015) & (hue >= 18) & (hue <= 235))
    result = {"fu_index": None, "fu_quality_score": None, "fu_color_name": "Unavailable",
              "dominant_rgb": np.median(sample, axis=0).astype(int).tolist(), "status": "insufficient_colour"}
    if valid.mean() < .5:
        return result
    low, angle, high = np.percentile(hue[valid], [25, 50, 75])
    if high - low > 25:
        result["status"] = "mixed_colours"
        return result
    index = int(np.argmin(np.abs(FU_ANGLES - (round(float(angle), 1) + hue_offset)))) + 1
    result.update(fu_index=index, fu_color_name=get_fu_color_name(index), status="estimated", hue_degrees=round(angle, 1),
                  hue_offset_degrees=hue_offset)
    return result
