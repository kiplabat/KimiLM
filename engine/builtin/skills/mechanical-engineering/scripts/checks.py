"""Independent SI screens. Run with python3 checks.py --help."""
import argparse
import json
import math as m

def check(case, *x):
    if not all(m.isfinite(v) for v in x):
        raise ValueError("Use finite SI values")
    if case == 'shaft':
        d, moment, torque = x
        if d <= 0:
            raise ValueError("Diameter must be positive")
        s = 32*abs(moment)/(m.pi*d**3)
        t = 16*abs(torque)/(m.pi*d**3)
        return dict(bending_Pa=s, shear_Pa=t, von_Mises_Pa=m.hypot(s,m.sqrt(3)*t))
    if case == 'beam':
        L, E, I, F = x
        if min(L,E,I)<=0:
            raise ValueError("Length, modulus and inertia must be positive")
        return dict(reaction_each_N=F/2, midspan_Nm=F*L/4, displacement_m=F*L**3/(48*E*I))
    if case == 'mode':
        mass,k,c = x
        if min(mass,k)<=0 or c<0:
            raise ValueError("Require positive mass and stiffness and nonnegative damping")
        w=m.sqrt(k/mass)
        z=c/(2*mass*w)
        return dict(natural_Hz=w/(2*m.pi), damping_ratio=z, oscillation_Hz=w*m.sqrt(1-z*z)/(2*m.pi) if z<1 else None)
    if case == 'pump':
        rho,q,h,eta = x
        if min(rho,q,h,eta)<=0 or eta>1:
            raise ValueError("Require positive inputs and efficiency at most one")
        power=rho*9.80665*q*h
        return dict(hydraulic_W=power,shaft_input_W=power/eta)
    if case == 'column':
        Le,E,I,A,Sy = x
        if min(x)<=0:
            raise ValueError("Require positive inputs")
        slender=Le/m.sqrt(I/A)
        limit=m.sqrt(2*m.pi**2*E/Sy)
        euler=m.pi**2*E*I/Le**2
        if slender>=limit:
            return dict(slenderness=slender,transition=limit,model='Euler',critical_N=euler)
        return dict(slenderness=slender,transition=limit,model='Johnson',
                    critical_N=A*Sy*(1-(slender/limit)**2/2))
    if case == 'fatigue':
        amp,mean,Se,Sut,Sy = x
        if amp<0 or min(Se,Sut,Sy)<=0:
            raise ValueError("Require nonnegative amplitude and positive strengths")
        # Compressive mean stress earns no credit in this screen.
        use=amp/Se+max(mean,0)/Sut
        peak=(amp+abs(mean))/Sy
        return dict(goodman_factor=1/use if use else None, yield_factor=1/peak if peak else None,
                    governs=None if not peak else 'fatigue' if use>peak else 'yield')
    if case == 'bearing':
        Cr,P,exponent,rpm = x
        if min(x)<=0 or not (exponent==3 or abs(exponent-10/3)<.01):
            raise ValueError("Require positive inputs and exponent 3 (ball) or 3.3333 (roller)")
        life=(Cr/P)**exponent
        return dict(L10_million_rev=life,L10_hours=life*1e6/(60*rpm))
    if case == 'bolt':
        pre,ext,kb,km = x
        if min(pre,kb,km)<=0 or ext<0:
            raise ValueError("Require positive preload and stiffness and nonnegative external load")
        share=kb/(kb+km)
        part=pre/(1-share)
        if ext<part:
            bolt,clamp=pre+share*ext,pre-(1-share)*ext
        else:
            bolt,clamp=ext,0.0
        return dict(load_share=share,separation_load_N=part,bolt_N=bolt,clamp_N=clamp,separated=ext>=part)
    raise ValueError(case)

def selftest():
    near=lambda a,b: m.isclose(a,b,rel_tol=1e-9)
    assert near(check('shaft',.1,0,m.pi*1e-3/16)['shear_Pa'],1)
    assert near(check('beam',2,1,1,48)['displacement_m'],8)
    assert near(check('mode',1,4*m.pi**2,0)['oscillation_Hz'],1)
    assert check('mode',1,1,2)['oscillation_Hz'] is None
    assert near(check('pump',1000,.01,10,.5)['shaft_input_W'],1961.33)
    # Both column formulas give half of squash load at the transition.
    E,Sy=200e9,250e6
    lim=m.sqrt(2*m.pi**2*E/Sy)
    for f in (.999999,1.000001):
        assert abs(check('column',lim*f,E,1,1,Sy)['critical_N']/Sy-.5)<1e-5
    r=check('fatigue',100,0,200,500,400)
    assert near(r['goodman_factor'],2) and r['governs']=='fatigue'
    assert check('fatigue',10,300,200,500,310)['governs']=='yield'
    assert near(check('bearing',2,1,3,1e6/60)['L10_hours'],8)
    r=check('bolt',100,50,1,3)
    assert near(r['bolt_N'],112.5) and near(r['clamp_N'],62.5) and near(r['bolt_N']-r['clamp_N'],50)
    assert check('bolt',100,200,1,3)['separated']
    for bad in [('shaft',0,1,1),('pump',1,1,1,2),('bearing',1,1,2,1),('bolt',-1,1,1,1)]:
        try:
            check(*bad)
        except ValueError:
            continue
        raise AssertionError(bad)
    return dict(selftest='passed')

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='case',required=True)
    for key,args in dict(shaft='d_m M_Nm T_Nm',beam='L_m E_Pa I_m4 F_N',
                         mode='mass_kg k_N_per_m c_Ns_per_m',pump='rho_kg_per_m3 Q_m3_per_s head_m eta',
                         column='Leff_m E_Pa I_m4 A_m2 Sy_Pa',fatigue='amplitude_Pa mean_Pa Se_Pa Sut_Pa Sy_Pa',
                         bearing='C_N P_N exponent rpm',bolt='preload_N external_N kb_N_per_m km_N_per_m',
                         selftest='').items():
        q=sub.add_parser(key,help=args)
        q.set_defaults(values=[])
        if args:
            q.add_argument('values',nargs=len(args.split()),metavar='SI',help=args)
    a=parser.parse_args()
    try:
        print(json.dumps(selftest() if a.case=='selftest' else check(a.case,*map(float,a.values)),allow_nan=False))
    except (ArithmeticError,ValueError) as exc:
        parser.error(str(exc))
