"""Independent SI screens for common electrical estimates. Standard library only.

buck     Vin V, Vout V, L H, fs Hz, load A          ideal switches, steady state
motor    shaft W, efficiency, line-line V, PF       balanced three-phase running current
drop     A, ohm/km, reactance ohm/km, m, PF, V, 1|3 lagging load, approximate, route length one way
rcload   series ohm, shunt F, load ohm              ideal source, first order
string   Voc V at STC, coefficient %/degC, coldest cell degC, inverter max V
store    load W, hours, depth of discharge, efficiency, bus V    constant load
selftest
"""
import argparse
import json
import math as m

NAMES = dict(buck=5, motor=4, drop=7, rcload=3, string=4, store=5, selftest=0)

def need(ok, text):
    if not ok:
        raise ValueError(text)

def check(case, *x):
    need(len(x) == NAMES[case], f"{case} takes {NAMES[case]} values")
    need(all(m.isfinite(v) for v in x), "Use finite values")
    if case == "buck":
        vin, vout, ind, fs, load = x
        need(min(x) > 0 and vout < vin, "Require positive inputs and Vout below Vin")
        d = vout/vin
        ripple = (vin-vout)*d/(ind*fs)
        ccm = load >= ripple/2
        out = dict(duty=d, ripple_pp_A=ripple, boundary_load_A=ripple/2, continuous=ccm,
                   peak_A=load+ripple/2)
        if not ccm:
            out = dict(boundary_load_A=ripple/2, continuous=False,
                       warning="Load is below the boundary. Duty, ripple and peak need a discontinuous model")
        return out
    if case == "motor":
        shaft, eta, vll, pf = x
        need(min(x) > 0 and eta <= 1 and pf <= 1, "Require positive inputs, efficiency and PF at most one")
        p = shaft/eta
        return dict(input_W=p, apparent_VA=p/pf, reactive_var=p*m.sqrt(1/pf**2-1),
                    line_A=p/(m.sqrt(3)*vll*pf))
    if case == "drop":
        amps, r, xl, metres, pf, volts, phases = x
        need(min(amps, xl) >= 0 and min(r, metres, pf, volts) > 0 and pf <= 1, "Check signs and power factor")
        need(phases in (1, 3), "Phases must be 1 or 3")
        k = 2 if phases == 1 else m.sqrt(3)
        dv = k*amps*metres/1000*(r*pf+xl*m.sqrt(1-pf*pf))
        out = dict(drop_V=dv, drop_percent=100*dv/volts)
        if dv > .1*volts:
            out["warning"] = "Drop above 10 percent. The approximation and constant-current assumption are weak"
        return out
    if case == "rcload":
        rs, c, rl = x
        need(min(x) > 0, "Require positive inputs")
        tau = rs*rl/(rs+rl)*c
        return dict(dc_gain=rl/(rs+rl), tau_s=tau, pole_Hz=1/(2*m.pi*tau), unloaded_pole_Hz=1/(2*m.pi*rs*c))
    if case == "string":
        voc, coeff, cold, vmax = x
        need(min(voc, vmax) > 0 and coeff <= 0, "Require positive voltages and a zero or negative coefficient")
        need(-90 <= cold <= 90, "Check the cell temperature in degC")
        each = voc*(1+coeff/100*(cold-25))
        count = m.floor(vmax/each)
        return dict(cold_Voc_each_V=each, max_modules=count, string_Voc_V=count*each)
    if case == "store":
        load, hours, dod, eta, bus = x
        need(min(x) > 0 and max(dod, eta) <= 1, "Require positive inputs, fractions at most one")
        wh = load*hours/(dod*eta)
        return dict(nominal_Wh=wh, nominal_Ah=wh/bus, bus_A=load/(eta*bus))
    raise ValueError(case)

def selftest():
    near = m.isclose
    r = check("buck", 12, 6, 1e-5, 3e5, 2)
    assert near(r["duty"], .5) and near(r["ripple_pp_A"], 1) and near(r["peak_A"], 2.5)
    assert not check("buck", 12, 6, 1e-5, 3e5, .4)["continuous"]
    r = check("motor", 9000, .9, 400, .8)
    assert near(r["input_W"], 10000) and near(r["reactive_var"], 7500)
    assert near(m.sqrt(3)*400*r["line_A"], 12500)
    assert near(check("drop", 10, 1, 0, 100, 1, 230, 1)["drop_V"], 2)
    assert near(check("drop", 10, 3, 4, 1000, .6, 400, 3)["drop_V"], m.sqrt(3)*50)
    r = check("rcload", 1000, 1e-6, 1000)
    assert near(r["dc_gain"], .5) and near(r["tau_s"], 5e-4) and near(r["pole_Hz"], 2*r["unloaded_pole_Hz"])
    r = check("string", 40, -.3, 5, 600)
    assert near(r["cold_Voc_each_V"], 42.4) and r["max_modules"] == 14
    assert near(check("store", 100, 8, .8, .9, 48)["nominal_Wh"], 1111.1111111111)
    for bad in [("buck", 5, 12, 1, 1, 1), ("motor", 1, 2, 1, 1), ("drop", 1, 1, 1, 1, 1, 1, 2), ("string", 40, .3, 5, 600)]:
        try:
            check(*bad)
        except ValueError:
            continue
        raise AssertionError(bad)
    return dict(selftest="passed")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("case", choices=NAMES)
    parser.add_argument("values", nargs="*", type=float)
    args = parser.parse_args()
    try:
        result = selftest() if args.case == "selftest" else check(args.case, *args.values)
        print(json.dumps(result, allow_nan=False))
    except (ValueError, ArithmeticError) as error:
        parser.error(str(error))
