"""Independent scalar checks. Use consistent units throughout each input set."""
import argparse
import math
import json

def check(mode, *v):
    if not all(math.isfinite(x) for x in v):
        raise ValueError("finite numbers required")
    if mode == "closure":
        feed, out, generation, accumulation = v
        residual = math.fsum([feed, generation, -out, -accumulation])
        scale = max(map(abs,v))
        return dict(residual=residual, relative=residual/scale if scale else None)
    if mode == "lever":
        a, bulk, b = v
        if not 0 <= a <= bulk <= b <= 1 or a == b:
            raise ValueError("require 0 <= alpha <= bulk <= beta <= 1 and distinct endpoints")
        f = (bulk-a)/(b-a)
        return dict(alpha=1-f,beta=f,reconstructed=(1-f)*a+f*b)
    if mode == "bragg":
        wavelength, two_theta, order = v
        if wavelength <= 0 or not 0 < two_theta <= 180 or order < 1 or int(order)!=order:
            raise ValueError("check wavelength, angle and integer order")
        return dict(spacing=order*wavelength/(2*math.sin(math.radians(two_theta/2))))
    if mode == "counts":
        gross, t_gross, back, t_back = v
        if min(gross, back) < 0 or min(t_gross, t_back) <= 0:
            raise ValueError("require nonnegative counts and positive live times")
        ratio = t_gross/t_back
        expected = back*ratio
        net = gross-expected
        null_sd = math.sqrt(expected*(1+ratio))
        out = dict(net_counts=net, net_sd=math.sqrt(gross+back*ratio**2), net_rate=net/t_gross,
                   decision_threshold=1.645*null_sd, detection_limit=2.71+3.29*null_sd)
        out["detected"] = net > out["decision_threshold"]
        if back < 20:
            out["warning"] = "Few background counts. The normal approximation is weak, use exact Poisson limits"
        return out
    if mode == "oxide":
        atomic, atoms, molar = v
        if min(v) <= 0 or int(atoms) != atoms or atomic*atoms >= molar:
            raise ValueError("require positive masses, whole atoms and element mass below oxide mass")
        f = atomic*atoms/molar
        return dict(element_per_oxide=f, oxide_per_element=1/f)
    if mode == "lmtd":
        hot_in, hot_out, cold_in, cold_out = v
        if hot_out > hot_in or cold_out < cold_in:
            raise ValueError("hot stream must cool and cold stream must heat")
        a, b = hot_in-cold_out, hot_out-cold_in
        if min(a, b) <= 0:
            raise ValueError("temperature cross at a terminal, countercurrent duty is infeasible")
        mean = (a+b)/2 if abs(a-b) < 1e-6*max(a, b) else (a-b)/math.log(a/b)
        return dict(approach_hot_end=a, approach_cold_end=b, lmtd=mean)
    if mode == "arrhenius":
        energy, t1, t2 = v
        if min(t1, t2) <= 0 or energy < 0:
            raise ValueError("require kelvin and nonnegative activation energy")
        return dict(ratio_T2_over_T1=math.exp(energy/8.314462618*(1/t1-1/t2)))
    raise ValueError("unknown check")

def test():
    assert check("closure",100,100,0,0)["residual"] == 0
    assert check("closure",5,3,-1,2)["residual"] == -1
    assert check("closure",0,0,0,0)["relative"] is None
    assert math.isclose(check("lever",.1,.2,.5)["beta"],.25)
    assert check("lever",0,1,1)["alpha"] == 0
    assert math.isclose(check("bragg",1,60,1)["spacing"],1)
    r = check("counts",10200,100,10000,100)
    assert math.isclose(r["net_counts"],200) and not r["detected"]
    assert abs(r["decision_threshold"]-2.33*100)<1 and abs(r["detection_limit"]-(2.71+4.65*100))<1
    assert check("counts",10300,100,10000,100)["detected"]
    assert math.isclose(check("counts",500,50,2000,200)["net_counts"],0)
    assert abs(check("oxide",138.905,2,325.808)["element_per_oxide"]-.8527)<1e-4
    assert math.isclose(check("lmtd",100,60,20,60)["lmtd"],40)
    assert math.isclose(check("lmtd",100,50,20,40)["lmtd"],30/math.log(2))
    assert math.isclose(check("arrhenius",8.314462618*600*math.log(2),300,600)["ratio_T2_over_T1"],2)
    for mode,v in [("lmtd",(100,30,20,110)),("oxide",(200,2,300)),("counts",(1,0,1,1)),("lever",(0,.6,.3)),("lever",(.1,.1,.1)),("bragg",(1,0,1)),("closure",(1,2,3,math.nan))]:
        try:
            check(mode,*v)
        except ValueError:
            continue
        raise AssertionError(mode)
    return dict(selftest="passed")

if __name__ == "__main__":
    parser=argparse.ArgumentParser(description="closure IN OUT NET_GENERATION ACCUMULATION (same rate units, relative residual scaled by largest absolute term), lever ALPHA BULK BETA (fractions), bragg WAVELENGTH TWO_THETA_DEGREES ORDER (spacing in wavelength units), counts GROSS LIVE_TIME BACKGROUND LIVE_TIME (Poisson region counting with Currie 5 percent limits in counts), oxide ATOMIC_MASS ATOMS OXIDE_MOLAR_MASS, lmtd HOT_IN HOT_OUT COLD_IN COLD_OUT (countercurrent), arrhenius EA_J_PER_MOL T1_K T2_K (rate or diffusivity ratio), selftest")
    parser.add_argument("mode",choices=["closure","lever","bragg","counts","oxide","lmtd","arrhenius","selftest"])
    parser.add_argument("values",nargs="*",type=float)
    args=parser.parse_args()
    try:
        result=test(*args.values) if args.mode=="selftest" else check(args.mode,*args.values)
        print(json.dumps(result,allow_nan=False))
    except (ValueError,OverflowError,TypeError) as error:
        parser.error(str(error))
