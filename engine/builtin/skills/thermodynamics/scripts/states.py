"""Small state calculations with stated idealisations. No external packages.

flash   isothermal two-phase split at fixed K values
moist   humid air from dry-bulb temperature, relative humidity and pressure
limits  reversible bounds between two reservoirs, with second-law efficiency of a real COP
"""
import argparse
import json
import math

def flash(z, k):
    """Rachford-Rice split. Molar basis, K = y/x held constant."""
    if len(z) != len(k) or len(z) < 2:
        raise ValueError("Give the same number of z and K values, at least two")
    if any(not math.isfinite(v) or v <= 0 for v in list(z)+list(k)):
        raise ValueError("z and K must be positive and finite")
    if abs(math.fsum(z)-1) > 1e-6:
        raise ValueError("z must sum to 1")
    if all(abs(v-1) < 1e-9 for v in k):
        raise ValueError("All K near 1, the split is degenerate")
    def g(b):
        return math.fsum(a*(v-1)/(1+b*(v-1)) for a, v in zip(z, k))
    if g(0) <= 0:
        return dict(state="liquid or bubble point at these K", vapour_fraction=0.0)
    if g(1) >= 0:
        return dict(state="vapour or dew point at these K", vapour_fraction=1.0)
    lo, hi = 0.0, 1.0
    for _ in range(100):
        b = (lo+hi)/2
        if g(b) > 0:
            lo = b
        else:
            hi = b
    x = [a/(1+b*(v-1)) for a, v in zip(z, k)]
    return dict(state="two phase", vapour_fraction=b, x=x, y=[a*v for a, v in zip(x, k)])

def moist(t_c, rh, p_pa=101325.0):
    """Ideal moist air. Magnus fit over liquid water, about -45 to 60 degC."""
    if not -45 <= t_c <= 60:
        raise ValueError("Magnus fit used here is limited to -45 to 60 degC")
    if not 0 < rh <= 1:
        raise ValueError("Relative humidity is a fraction, above 0 and up to 1")
    psat = 611.2*math.exp(17.62*t_c/(243.12+t_c))
    pv = rh*psat
    if not math.isfinite(p_pa) or p_pa <= pv:
        raise ValueError("Total pressure must be finite and exceed vapour pressure")
    w = 0.622*pv/(p_pa-pv)
    a = math.log(pv/611.2)
    return dict(psat_Pa=psat, pv_Pa=pv, humidity_ratio_kg_kg=w, dew_point_C=243.12*a/(17.62-a),
                enthalpy_kJ_per_kg_dry_air=1.006*t_c+w*(2501+1.86*t_c))

def limits(cold_k, hot_k, cop=None):
    """Reservoir temperatures in kelvin. Optional measured cooling COP."""
    if not (math.isfinite(cold_k) and math.isfinite(hot_k) and 0 < cold_k < hot_k):
        raise ValueError("Require 0 < cold < hot in kelvin")
    best = cold_k/(hot_k-cold_k)
    out = dict(max_engine_efficiency=1-cold_k/hot_k, max_cooling_COP=best, max_heating_COP=best+1)
    if cop is not None:
        if not math.isfinite(cop) or cop <= 0:
            raise ValueError("COP must be positive")
        out["second_law_efficiency"] = cop/best
        if cop > best:
            out["warning"] = "COP exceeds the reversible limit. Check temperatures, boundary and measured power"
    return out

def test():
    r = flash([.5, .5], [2, .5])
    assert math.isclose(r["vapour_fraction"], .5) and math.isclose(r["x"][0], 1/3) and math.isclose(r["y"][0], 2/3)
    assert flash([.5, .5], [.5, .4])["vapour_fraction"] == 0 and flash([.5, .5], [3, 2])["vapour_fraction"] == 1
    a = moist(25, .5)
    assert abs(a["psat_Pa"]-3169) < 10 and abs(a["humidity_ratio_kg_kg"]-.0099) < 1e-4 and abs(a["dew_point_C"]-13.9) < .1
    assert math.isclose(moist(20, 1)["dew_point_C"], 20)
    r = limits(275, 300, 5.5)
    assert math.isclose(r["max_cooling_COP"], 11) and math.isclose(r["second_law_efficiency"], .5)
    assert "warning" in limits(275, 300, 12)
    print("Benchmarks passed")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    c = sub.add_parser("flash", help=flash.__doc__)
    c.add_argument("--z", type=float, nargs="+", required=True, help="overall mole fractions")
    c.add_argument("--k", type=float, nargs="+", required=True, help="K values in the same order")
    c = sub.add_parser("moist", help=moist.__doc__)
    c.add_argument("t_c", type=float, help="dry bulb, degC")
    c.add_argument("rh", type=float, help="fraction, 0 to 1")
    c.add_argument("--p-pa", type=float, default=101325.0, help="local absolute pressure")
    c = sub.add_parser("limits", help=limits.__doc__)
    c.add_argument("cold_k", type=float)
    c.add_argument("hot_k", type=float)
    c.add_argument("--cop", type=float)
    sub.add_parser("test", help="run benchmark cases")
    args = vars(parser.parse_args())
    command = args.pop("command")
    if command == "test":
        test()
    else:
        try:
            print(json.dumps(globals()[command](**args), indent=2, allow_nan=False))
        except (ValueError, ArithmeticError) as error:
            parser.error(str(error))
