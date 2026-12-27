from src.campus_evac.agents.coordinator_agent import CoordinatorAgent
from src.campus_evac.environment import load_campus
from src.campus_evac.planning.csp_allocator import SAMPLE_GROUPS


def block_north_exit(time, campus):
    if time == 2:
        print("!! Corridor J_N - E_N is now blocked")
        campus.set_blocked("J_N", "E_N")


coordinator = CoordinatorAgent(load_campus(), SAMPLE_GROUPS, waves=2)
print(coordinator.status_table(), end="\n\n")
coordinator.run(before_step=block_north_exit)
print("\n".join(coordinator.log), end="\n\n")
print(coordinator.status_table())
print("Exit load:", coordinator.exit_load())
