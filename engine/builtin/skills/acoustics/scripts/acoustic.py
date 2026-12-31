"""Small SI acoustic benchmarks. Pressures and phasors are RMS."""
import argparse
import math as m

def positive(*xs):
    if not all(m.isfinite(x) and x > 0 for x in xs):
        raise ValueError('expected finite positive values')

def levels(*db):
    """Independent levels with a shared reference and weighting."""
    if not db or not all(map(m.isfinite,db)):
        raise ValueError('supply finite levels')
    top=max(db)
    return top+10*m.log10(sum(10**((x-top)/10) for x in db))

def spl(pa,ref=20e-6):
    positive(pa,ref)
    return 20*(m.log10(pa)-m.log10(ref))

def modes(x,y,z,fmax,c=343):
    """All nonzero rigid rectangular cavity modes, preserving degeneracy."""
    positive(x,y,z,fmax,c)
    dims=(x,y,z)
    counts=[int(2*d*fmax/c)+1 for d in dims]
    if m.prod(counts)>2000000:
        raise ValueError('reduce frequency ceiling or use a modal density estimate')
    rows=[]
    for i in range(counts[0]):
        for j in range(counts[1]):
            for k in range(counts[2]):
                f=c/2*m.hypot(i/x,j/y,k/z)
                if 0<f<=fmax:
                    rows.append((f,i,j,k,('oblique','tangential','axial')[(i,j,k).count(0)]))
    return sorted(rows)

def decay(volume,surface,alpha,c=343):
    """Sabine and uniform Eyring estimates, seconds, no air loss."""
    positive(volume,surface,alpha,c)
    if alpha>=1:
        raise ValueError('require 0 < alpha < 1')
    t=24*m.log(10)*volume/(c*surface)
    return t/alpha,t/(-m.log1p(-alpha))

def interface(z1,z2):
    positive(z1,z2)
    r=(z2-z1)/(z2+z1)
    return r,r*r,4*(z1/(z1+z2))*(z2/(z1+z2))

def helmholtz(area,volume,effective_length,c=343):
    positive(area,volume,effective_length,c)
    return c/(2*m.pi)*m.sqrt(area/(volume*effective_length))

def isolation(f,f0,zeta):
    """Force transmissibility of a damped single-degree mount on a rigid base."""
    positive(f,f0)
    if not (m.isfinite(zeta) and zeta>=0):
        raise ValueError('require zeta >= 0')
    r=f/f0
    d=(1-r*r)**2+(2*zeta*r)**2
    if d==0:
        raise ValueError('undamped resonance is unbounded')
    t=m.sqrt((1+(2*zeta*r)**2)/d)
    return t,-20*m.log10(t)

def composite(*pairs):
    """Transmission loss of parallel direct paths given area, TL pairs."""
    if not pairs or len(pairs)%2:
        raise ValueError('supply area and TL in pairs')
    areas,tls=pairs[::2],pairs[1::2]
    positive(*areas)
    if not all(m.isfinite(x) and x>=0 for x in tls):
        raise ValueError('require finite TL >= 0')
    return 10*m.log10(sum(areas)/sum(s*10**(-x/10) for s,x in zip(areas,tls)))

def cancel(f,delay,gain=1):
    """Residual over original pressure for an antitone with timing and gain error."""
    positive(f,gain)
    if not m.isfinite(delay):
        raise ValueError('require finite delay')
    ratio=m.sqrt((1-gain)**2+4*gain*m.sin(m.pi*f*delay)**2)
    return ratio,-20*m.log10(ratio) if ratio else m.inf

def check():
    assert m.isclose(spl(1),93.979400087,abs_tol=1e-8)
    assert m.isclose(levels(60,60),63.010299957,abs_tol=1e-8)
    assert len(modes(4,4,4,43))==3
    first=modes(5,4,3,35)[0]
    assert m.isclose(first[0],34.3) and first[1:4]==(1,0,0)
    assert interface(1,1)==(0,0,1)
    assert m.isclose(sum(interface(2,5)[1:]),1)
    a,b=decay(100,100,.001)
    assert 0.999<b/a<1
    assert m.isclose(helmholtz(.01,.1,.1,2*m.pi),1)
    assert m.isclose(isolation(m.sqrt(2),1,.3)[0],1)
    assert m.isclose(isolation(3,1,0)[0],1/8)
    assert m.isclose(composite(99,200,1,0),20,abs_tol=1e-6)
    assert m.isclose(composite(3,40,7,40),40)
    assert m.isclose(cancel(100,.001)[0],.6180339887)
    assert m.isclose(cancel(100,0,.5)[0],.5)
    print('Benchmarks passed')

if __name__=='__main__':
    p=argparse.ArgumentParser(description='SI units. Optional last argument c in m/s where shown.')
    sub=p.add_subparsers(required=True)
    for fn,names,label in [
        (levels,'dB','incoherent sum dB'),(spl,'Pa ref_Pa?','dB re supplied reference (default 20 microPa)'),
        (modes,'Lx Ly Lz max_Hz c?','Hz nx ny nz type'),
        (decay,'V_m3 S_m2 alpha c?','Sabine_s Eyring_s'),
        (interface,'Z1 Z2','pressure_r power_R power_T (normal incidence, real specific impedances)'),
        (helmholtz,'neck_m2 cavity_m3 effective_m c?','Hz'),(isolation,'f_Hz natural_Hz zeta','force_transmissibility isolation_dB'),
        (composite,'S_m2_TL_dB','composite TL dB (repeat area then TL per element)'),
        (cancel,'f_Hz delay_s gain?','residual_pressure_ratio reduction_dB'),(check,'','')]:
        q=sub.add_parser(fn.__name__,help=label+' '+names)
        q.set_defaults(fn=fn,label=label)
        for name in names.split():
            q.add_argument(name.rstrip('?'),type=float,nargs='+' if fn in (levels,composite) else '?' if name.endswith('?') else None)
    args=vars(p.parse_args())
    fn=args.pop('fn')
    label=args.pop('label')
    try:
        out=fn(*(next(iter(args.values())) if fn in (levels,composite) else [v for v in args.values() if v is not None]))
        if label:
            print(label)
            for row in out if isinstance(out,list) else [out]:
                print(*(row if isinstance(row,tuple) else [row]))
    except (ValueError,OverflowError) as e:
        p.error(str(e))
