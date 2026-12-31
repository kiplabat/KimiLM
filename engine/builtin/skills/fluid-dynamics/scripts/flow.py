"""SI calculations for idealised flows and grid convergence. No external dependencies."""
import argparse
import json
import math as m


def pipe(rho, mu, diameter, length, velocity, roughness=0):
    """Fully developed Newtonian pipe, constant properties, speed magnitude."""
    if roughness >= diameter:
        raise ValueError("Roughness must be smaller than diameter")
    re = rho * velocity * diameter / mu
    out = dict(Re=re, Q_m3_s=m.pi * diameter**2 * velocity / 4)
    if re < 2300:
        f = 64 / re
        regime = "laminar"
    elif re < 4000:
        return dict(out, regime="transition", warning="No unique friction estimate")
    else:
        if roughness / diameter > 0.05 or re > 1e8:
            raise ValueError("Outside calculator's turbulent correlation range")
        lo, hi = 0., 100.
        for _ in range(70):
            x = (lo + hi) / 2
            if x + 2*m.log10(roughness/(3.7*diameter)+2.51*x/re) > 0:
                hi = x
            else:
                lo = x
        f = x**-2
        regime = "turbulent"
    return dict(out, regime=regime, Darcy_f=f,
                friction_drop_Pa=f*length/diameter*rho*velocity**2/2)


def discharge(rho, mu, diameter, length, drop, roughness=0):
    """Speed and flow in a straight pipe from a known friction pressure drop."""
    v = drop*diameter**2/(32*mu*length)
    if rho*v*diameter/mu < 2300:
        return dict(velocity_m_s=v, **pipe(rho, mu, diameter, length, v, roughness))
    fv2 = 2*diameter*drop/(rho*length)
    x = -2*m.log10(roughness/(3.7*diameter)+2.51*mu/(rho*diameter*m.sqrt(fv2)))
    if x > 0 and rho*x*m.sqrt(fv2)*diameter/mu >= 4000:
        v = x*m.sqrt(fv2)
        return dict(velocity_m_s=v, **pipe(rho, mu, diameter, length, v, roughness))
    return dict(regime="transition", warning="This drop falls between the laminar and turbulent branches")


def grid(coarse, medium, fine, ratio):
    """Observed order and extrapolated value from three equally refined grids."""
    if ratio <= 1:
        raise ValueError("Refinement ratio must exceed one")
    a, b = coarse-medium, medium-fine
    if a*b <= 0 or abs(b) >= abs(a):
        return dict(converging=False, spread=max(coarse, medium, fine)-min(coarse, medium, fine),
                    warning="Not monotone convergence. Report the spread and refine further")
    order = m.log(a/b)/m.log(ratio)
    step = (fine-medium)/(ratio**order-1)
    return dict(converging=True, observed_order=order, extrapolated=fine+step,
                fine_grid_uncertainty=1.25*abs(step),
                note="Compare the order with the scheme's formal order before trusting the extrapolation")


def wave(wavelength, depth, tension=0, rho=1000, gravity=9.81):
    """Small-amplitude waves on still, uniform liquid with a rigid bed."""
    k = 2*m.pi/wavelength
    t = m.tanh(k*depth)
    a = tension/rho
    b = gravity*k+a*k**3
    w = m.sqrt(b*t)
    cg = ((gravity+3*a*k*k)*t+b*depth*(1-t*t))/(2*w)
    return dict(kh=k*depth, omega_rad_s=w, period_s=2*m.pi/w,
                phase_m_s=w/k, group_m_s=cg)


def shock(mach, gamma=1.4):
    """Stationary normal shock in a calorically perfect gas."""
    if mach <= 1 or gamma <= 1:
        raise ValueError("Require upstream Mach and gamma both above one")
    s = mach**2
    r = (gamma+1)*s/(2+(gamma-1)*s)
    p = 1+2*gamma*(s-1)/(gamma+1)
    return dict(M2=mach/m.sqrt(p*r), rho2_rho1=r, p2_p1=p, T2_T1=p/r,
                p02_p01=m.exp((gamma*m.log(r)-m.log(p))/(gamma-1)))


def check():
    """Run benchmark cases."""
    assert m.isclose(pipe(1000, .001, .01, 1, .1)["friction_drop_Pa"], 32)
    assert m.isclose(discharge(1000, .001, .01, 1, 32)["velocity_m_s"], .1)
    for rough in (0, 1e-4):
        drop = pipe(1000, .001, .1, 10, 1.5, rough)["friction_drop_Pa"]
        assert m.isclose(discharge(1000, .001, .1, 10, drop, rough)["velocity_m_s"], 1.5, rel_tol=1e-9)
    assert discharge(1000, .001, .01, 1, 150)["regime"] == "transition"
    assert abs(wave(1, 10)["group_m_s"]/wave(1, 10)["phase_m_s"]-.5) < 1e-9
    assert m.isclose(shock(2)["p2_p1"], 4.5)
    g = grid(1.16, 1.04, 1.01, 2)
    assert m.isclose(g["observed_order"], 2) and m.isclose(g["extrapolated"], 1)
    assert not grid(1, 2, 1, 2)["converging"]
    return dict(benchmarks="passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(required=True)
    for func, required, optional in [
        (pipe, "rho mu diameter length velocity", dict(roughness=0)),
        (discharge, "rho mu diameter length drop", dict(roughness=0)),
        (grid, "coarse medium fine ratio", {}),
        (check, "", {}),
        (wave, "wavelength depth", dict(tension=0, rho=1000, gravity=9.81)),
        (shock, "mach", dict(gamma=1.4))
    ]:
        cmd = sub.add_parser(func.__name__, help=func.__doc__,
                             description=func.__doc__+" Use SI units.")
        cmd.set_defaults(run=func)
        for key in required.split():
            cmd.add_argument(key, type=float)
        for key, default in optional.items():
            cmd.add_argument("--"+key, type=float, default=default,
                             help=f"default {default}")
    args = vars(parser.parse_args())
    run = args.pop("run")
    for key, value in args.items():
        if key in ("coarse", "medium", "fine") and m.isfinite(value):
            continue
        if not m.isfinite(value) or value < 0 or (value == 0 and key not in ("roughness","tension")):
            parser.error(f"Invalid {key}")
    try:
        print(json.dumps(run(**args), indent=2, allow_nan=False))
    except (ValueError, ArithmeticError) as error:
        parser.error(str(error))
