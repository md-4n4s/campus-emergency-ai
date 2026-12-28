from src.campus_evac.environment import load_campus
from src.campus_evac.reasoning.probabilistic import STATES, UncertaintyModel


def show(model, title, risk=0.0):
    route = model.find_route("SPT", risk_aversion=risk)
    sim = model.simulate(route.path)
    print(f"{title}\n  route: {' > '.join(route.path)}  (cost {route.cost:.1f})")
    print(
        f"  P(open)={model.open_probability(route.path):.3f}  "
        f"simulated mean={sim['mean_time']:.1f}s  95th={sim['p95_time']:.1f}s"
    )


model = UncertaintyModel(load_campus())
show(model, "1. No reports")
for report in ("smoke", "no_smoke"):
    model.observe("SPT", "E_E", report)


def beliefs(title):
    belief = model.belief("SPT", "E_E")
    print(f"\n{title}:", ", ".join(f"{s}={p:.3f}" for s, p in zip(STATES, belief)))


beliefs("Conflicting reports on SPT-E_E")
show(model, "2. Expected cost only", risk=0.0)
show(model, "3. Risk-averse", risk=2.0)
model.observe("SPT", "E_E", "smoke")
beliefs("Another smoke report")
show(model, "4. Expected cost only", risk=0.0)
