"""Test the GPU correlator mode of the DaqReceiver with a fake correlator package."""

import logging
import sys
import types
from pathlib import Path
from typing import Any, Callable, Optional

import h5py
import numpy as np
import pytest

from ska_low_mccs_daq.pydaq.daq_receiver_interface import DaqModes, DaqReceiver

NOF_TILES = 2
NOF_RECEIVERS = NOF_TILES * 16
NOF_BASELINES = NOF_RECEIVERS * (NOF_RECEIVERS + 1) // 2


def make_integration(channel: int, timestamp: float) -> types.SimpleNamespace:
    """
    Make an object with the attributes of ska_low_mccs_correlator.Integration.

    :param channel: the channel of the integration.
    :param timestamp: the start of the integration, as a Unix time.

    :return: the integration.
    """
    rng = np.random.default_rng(channel)
    visibilities = rng.normal(size=(NOF_BASELINES, 4)) + 1j * rng.normal(
        size=(NOF_BASELINES, 4)
    )
    return types.SimpleNamespace(
        channel=channel,
        timestamp=timestamp,
        nof_packets=28672,
        valid_samples=np.full(NOF_RECEIVERS, 1835008, dtype=np.uint32),
        station_ids=np.array([345, 0], dtype=np.uint16),
        gpu_h2d_ms=1.5,
        gpu_kernel_ms=2.0,
        gpu_d2h_ms=0.5,
        visibilities=visibilities.astype(np.complex64),
    )


class FakeCorrelator:
    """Records how the DAQ uses ska_low_mccs_correlator.Correlator."""

    def __init__(
        self: "FakeCorrelator",
        config: types.SimpleNamespace,
        on_integration: Callable[[Any], None],
        packets: Optional[list[bytes]] = None,
        logger: Optional[logging.Logger] = None,
    ) -> None:
        """
        Record the arguments, as the real constructor takes them.

        :param config: the correlator configuration.
        :param on_integration: the integration callback.
        :param packets: the replay packets, which the DAQ never gives.
        :param logger: the injected logger.
        """
        self.config = config
        self.on_integration = on_integration
        self.packets = packets
        self.logger = logger
        self.running = False

    def start(self: "FakeCorrelator") -> None:
        """Start the fake correlator."""
        self.running = True

    def stop(self: "FakeCorrelator") -> None:
        """Deliver the open integration, as the real stop does."""
        self.on_integration(make_integration(101, 2000.0))
        self.running = False


@pytest.fixture(name="correlator_package")
def correlator_package_fixture(
    monkeypatch: pytest.MonkeyPatch,
) -> types.ModuleType:
    """
    Install a fake ska_low_mccs_correlator package.

    :param monkeypatch: the pytest monkeypatch fixture.

    :return: the fake package.
    """
    package = types.ModuleType("ska_low_mccs_correlator")
    package.Correlator = FakeCorrelator  # type: ignore[attr-defined]
    package.CorrelatorConfig = types.SimpleNamespace  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "ska_low_mccs_correlator", package)
    return package


@pytest.fixture(name="daq")
def daq_fixture(tmp_path: Path) -> DaqReceiver:
    """
    Make a configured DaqReceiver. The GPU correlator mode needs no DAQ library.

    :param tmp_path: the directory for the correlation files.

    :return: the DaqReceiver.
    """
    daq = DaqReceiver(logging.getLogger("test.daq"))
    daq.populate_configuration(
        {
            "directory": str(tmp_path),
            "receiver_interface": "eth9",
            "receiver_ip": "10.0.0.2",
            "receiver_ports": "4661",
            "nof_tiles": NOF_TILES,
            "gpu_correlator_samples_per_chunk": 32768,
        }
    )
    return daq


@pytest.mark.parametrize(
    ("mode", "name"),
    [
        (DaqModes.GPU_CORRELATOR_DATA, "gpu_correlator"),
        # For a quick test, the GPU correlator replaces the TCC consumer.
        (DaqModes.TC_CORRELATOR_DATA, "tc_correlator"),
    ],
)
def test_gpu_correlator_writes_and_reports_each_integration(
    correlator_package: types.ModuleType, daq: DaqReceiver, mode: DaqModes, name: str
) -> None:
    """
    Test the GPU correlator mode from start to stop.

    :param correlator_package: the fake ska_low_mccs_correlator package.
    :param daq: the DaqReceiver under test.
    :param mode: the mode that runs the GPU correlator.
    :param name: the data mode in the reports.
    """
    reports: list[tuple[tuple, dict]] = []
    daq.start_daq(
        mode,
        callbacks=lambda *args, **kwargs: reports.append((args, kwargs)),
    )
    correlator = daq._gpu_correlator
    assert isinstance(correlator, FakeCorrelator)
    assert correlator.running
    assert vars(correlator.config) == {
        "interface": "eth9",
        "ip": "10.0.0.2",
        "port": 4661,
        "nof_tiles": NOF_TILES,
        "samples_per_integration": 1835008,
        "samples_per_chunk": 32768,
    }
    assert correlator.packets is None
    assert correlator.logger is daq._logger
    assert daq._running_consumers[mode]

    first = make_integration(100, 1000.0)
    correlator.on_integration(first)
    daq._stop_gpu_correlator()  # stop_daq also stops the receiver of the DAQ library

    assert not correlator.running
    assert not daq._running_consumers[mode]
    assert mode not in daq._timestamps
    assert len(reports) == 2  # the last one comes from stop
    (data_mode, filename), attributes = reports[0]
    assert data_mode == name
    assert attributes == {
        "nof_packets": 28672,
        "nof_samples": 1835008,
        "correlator_time_taken": 4.0,
        "host_to_device_copy_time": 1.5,
        "correlator_solve_time": 2.0,
        "device_to_host_copy_time": 0.5,
        "station_ids": {0: 345},
    }
    with h5py.File(filename, "r") as f:
        np.testing.assert_array_equal(
            f["correlation_matrix"]["data"][0, 0], first.visibilities
        )


def test_gpu_correlator_needs_the_package(
    monkeypatch: pytest.MonkeyPatch, daq: DaqReceiver
) -> None:
    """
    Test that the mode names the missing package.

    :param monkeypatch: the pytest monkeypatch fixture.
    :param daq: the DaqReceiver under test.
    """
    monkeypatch.setitem(sys.modules, "ska_low_mccs_correlator", None)
    with pytest.raises(Exception, match="needs the ska-low-mccs-correlator package"):
        daq.start_daq(DaqModes.GPU_CORRELATOR_DATA)
    assert not daq._running_consumers.get(DaqModes.GPU_CORRELATOR_DATA, False)
