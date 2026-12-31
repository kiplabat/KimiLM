"""Fit one ideal parallel RC relaxation in series with a resistance."""
import argparse
import json
import numpy as np
from scipy.optimize import least_squares


def fit(f, re, im, weight="unit"):
    a = np.array([f, re, im], dtype=float)
    if a.ndim != 2 or not np.isfinite(a).all() or np.any(a[0] <= 0) or len(np.unique(a[0])) < 5:
        raise ValueError("Require finite observations at five or more distinct positive frequencies")
    f, re, im = a[:, a[0].argsort()]
    if min(im) >= 0:
        raise ValueError("Expected negative imaginary arc. Check signed Im(Z) and model choice")
    w = 2*np.pi*f
    scale = np.max(np.hypot(re, im))
    guess = [max(min(re), scale*1e-7), max(np.ptp(re), -2*min(im)), 1/w[im.argmin()]]

    size = scale if weight == "unit" else np.hypot(re, im)
    if np.any(size == 0):
        raise ValueError("Modulus weighting needs nonzero impedance at every frequency")

    def misfit(x):
        rs, rp, tau = np.exp(x)
        return rs + rp/(1+1j*w*tau) - (re+1j*im)

    def residual(x):
        delta = misfit(x)/size
        return np.r_[delta.real, delta.imag]

    out = least_squares(residual, np.log(guess), max_nfev=3000, gtol=1e-13)
    if not out.success:
        raise ValueError(out.message)
    rs, rp, tau = np.exp(out.x)
    peak = 1/(2*np.pi*tau)
    cond = np.linalg.cond(out.jac)
    flags = []
    if not f[0] < peak < f[-1]:
        flags.append("Peak outside measured interior. Parameters extrapolated")
    elif f[0] > peak/10 or f[-1] < peak*10:
        flags.append("Less than one decade on either side of peak. Inspect identifiability")
    if cond > 1e6:
        flags.append("Poorly conditioned log-parameter Jacobian")
    delta = misfit(out.x)
    d = np.vstack((delta.real, delta.imag))
    errors = None
    if cond <= 1e6:
        cov = np.linalg.inv(out.jac.T @ out.jac)*np.sum(out.fun**2)/(out.fun.size-3)
        errors = dict(zip(("Rs","Rp","tau"), np.sqrt(np.diag(cov)).tolist()))
    signs = np.sign(d)
    if len(f) >= 20 and np.sqrt(np.mean(d*d)) > 1e-9*scale and (
            np.sum(signs[:,1:] != signs[:,:-1], axis=1) < (len(f)-1)/4).any():
        flags.append("Residuals run in long same-sign stretches. One ideal RC arc may be the wrong model")
    return dict(Rs_ohm=rs, Rp_ohm=rp, C_F=tau/rp, tau_s=tau, peak_Hz=peak,
                complex_rmse_ohm=np.sqrt(np.mean(np.sum(d*d,axis=0))),
                weight=weight, relative_standard_error=errors,
                condition=float(cond) if np.isfinite(cond) else None, warnings=flags,
                residuals_f_Hz_model_minus_data_re_im_ohm=np.column_stack((f,d.T)).tolist())


def selftest():
    rng = np.random.default_rng(0)
    f = np.logspace(-2, 4, 49)
    w = 2*np.pi*f
    z = .02 + .05/(1+1j*w*.01)
    for weight in ("unit", "modulus"):
        r = fit(f, z.real, z.imag, weight)
        assert np.allclose([r["Rs_ohm"], r["Rp_ohm"], r["tau_s"]], [.02, .05, .01], rtol=1e-5) and not r["warnings"]
    noisy = z + 1e-4*(rng.normal(size=49)+1j*rng.normal(size=49))
    r = fit(f, noisy.real, noisy.imag)
    assert abs(r["Rp_ohm"]/.05-1) < 5*r["relative_standard_error"]["Rp"] < .05 and not r["warnings"]
    depressed = .02 + .05/(1+(1j*w*.01)**.7)
    assert any("wrong model" in t for t in fit(f, depressed.real, depressed.imag)["warnings"])
    try:
        fit(f, z.real, -z.imag)
    except ValueError:
        return dict(selftest="passed")
    raise AssertionError("sign check")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", nargs="?")
    parser.add_argument("--weight", choices=["unit","modulus"], default="unit")
    parser.add_argument("--summary", action="store_true", help="omit the residual table")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()
    if args.selftest:
        print(json.dumps(selftest()))
        raise SystemExit
    if not args.csv:
        parser.error("supply a CSV file or --selftest")
    try:
        data = np.genfromtxt(args.csv, names=True, delimiter=",", ndmin=1)
        result = fit(*(data[k] for k in ("f_hz","re_ohm","im_ohm")), weight=args.weight)
        if args.summary:
            result.pop("residuals_f_Hz_model_minus_data_re_im_ohm")
        print(json.dumps(result, allow_nan=False, indent=2))
    except (OSError, ValueError, KeyError) as exc:
        parser.error(str(exc))
