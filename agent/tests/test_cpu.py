from collections.abc import Callable, Iterator

from openops_agent.cpu import CpuSampler
from openops_agent.procfs import CpuTimes


def sequence[T](*values: T) -> Callable[[], T]:
    items: Iterator[T] = iter(values)
    return lambda: next(items)


def test_first_sample_is_none() -> None:
    sampler = CpuSampler(read_host=sequence(CpuTimes(150, 1000)))
    assert sampler.sample() is None


def test_host_percentage() -> None:
    sampler = CpuSampler(read_host=sequence(CpuTimes(150, 1000), CpuTimes(650, 2000)))
    sampler.sample()
    assert sampler.sample() == 50.0


def test_cgroup_percentage_relative_to_limit() -> None:
    sampler = CpuSampler(
        read_cgroup_usec=sequence(0, 500_000), cpus=0.5, clock=sequence(10.0, 11.0)
    )
    sampler.sample()
    assert sampler.sample() == 100.0


def test_cgroup_percentage_is_clamped() -> None:
    sampler = CpuSampler(read_cgroup_usec=sequence(0, 900_000), cpus=0.5, clock=sequence(0.0, 1.0))
    sampler.sample()
    assert sampler.sample() == 100.0


def test_cpu_counter_reset_returns_none() -> None:
    sampler = CpuSampler(
        read_cgroup_usec=sequence(1_000_000, 10, 250_010),
        cpus=1.0,
        clock=sequence(0.0, 1.0, 2.0),
    )
    sampler.sample()
    assert sampler.sample() is None
    assert sampler.sample() == 25.0
