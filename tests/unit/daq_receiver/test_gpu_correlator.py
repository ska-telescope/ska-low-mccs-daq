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
            "gpu_correlator_open_chunks": 10,
        }
    )
    return daq


def test_gpu_correlator_writes_and_reports_each_integration(
    correlator_package: types.ModuleType, daq: DaqReceiver
) -> None:
    """
    Test the GPU correlator mode from start to stop.

    :param correlator_package: the fake ska_low_mccs_correlator package.
    :param daq: the DaqReceiver under test.
    """
    reports: list[tuple[tuple, dict]] = []
    daq.start_daq(
        DaqModes.GPU_CORRELATOR_DATA,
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
        "open_chunks": 10,
    }
    assert correlator.packets is None
    assert correlator.logger is daq._logger
    assert daq._running_consumers[DaqModes.GPU_CORRELATOR_DATA]

    first = make_integration(100, 1000.0)
    correlator.on_integration(first)
    daq._stop_gpu_correlator()  # stop_daq also stops the receiver of the DAQ library

    assert not correlator.running
    assert not daq._running_consumers[DaqModes.GPU_CORRELATOR_DATA]
    assert DaqModes.GPU_CORRELATOR_DATA not in daq._timestamps
    assert len(reports) == 2  # the last one comes from stop
    (mode, filename), attributes = reports[0]
    assert mode == "gpu_correlator"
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


def test_tc_correlator_implementation_selects_the_correlator(
    correlator_package: types.ModuleType,
    daq: DaqReceiver,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """
    Test that TC_CORRELATOR_DATA runs the implementation of the configuration.

    :param correlator_package: the fake ska_low_mccs_correlator package.
    :param daq: the DaqReceiver under test.
    :param monkeypatch: the pytest monkeypatch fixture.
    """
    mode = DaqModes.TC_CORRELATOR_DATA
    success = daq.Result.Success
    calls: list[str] = []

    def _start_consumer(name: str, *_: Any, **__: Any) -> Any:
        calls.append(name)
        return success

    def _stop_consumer(name: str) -> Any:
        calls.append(f"stop {name}")
        return success

    # The DAQ library, which the unit tests do not have
    monkeypatch.setattr(daq, "_start_consumer", _start_consumer)
    monkeypatch.setattr(daq, "_stop_consumer", _stop_consumer)
    monkeypatch.setattr(daq, "_call_start_receiver", lambda *_: success.value)
    monkeypatch.setattr(daq, "_call_add_receiver_port", lambda _: success.value)
    monkeypatch.setattr(daq, "_call_stop_receiver", lambda: success.value)
    reports: list[str] = []

    def _start() -> None:
        daq.start_daq(mode, callbacks=lambda name, *_, **__: reports.append(name))

    assert daq.running_tc_correlator is None
    _start()
    assert daq.running_tc_correlator == "daq"
    # A new setting applies at the next start, so stop still stops the TCC consumer
    daq.populate_configuration({"tc_correlator_implementation": "gpu"})
    assert daq.running_tc_correlator == "daq"
    daq.stop_daq()
    assert calls == ["tensorcorrelator", "stop tensorcorrelator"]

    # A configuration without the key keeps it, as in a calibration sweep
    daq.populate_configuration({"nof_tiles": NOF_TILES})
    _start()
    assert daq.running_tc_correlator == "gpu"
    correlator = daq._gpu_correlator
    assert isinstance(correlator, FakeCorrelator)
    correlator.on_integration(make_integration(100, 1000.0))
    with pytest.raises(Exception, match="already runs as TC_CORRELATOR_DATA"):
        daq.start_daq(DaqModes.GPU_CORRELATOR_DATA)
    daq.populate_configuration({"tc_correlator_implementation": "daq"})
    daq.stop_daq()
    assert daq.running_tc_correlator is None
    assert reports == ["tc_correlator", "tc_correlator"]
    assert calls == ["tensorcorrelator", "stop tensorcorrelator"]


@pytest.mark.parametrize(
    ("implementation", "modes", "expected"),
    [
        ("gpu", [DaqModes.TC_CORRELATOR_DATA], []),
        ("daq", [DaqModes.GPU_CORRELATOR_DATA], []),
        (
            "daq",
            [DaqModes.TC_CORRELATOR_DATA],
            ["receiver", "port 4660", "tensorcorrelator"],
        ),
        (
            "gpu",
            [DaqModes.TC_CORRELATOR_DATA, DaqModes.RAW_DATA, DaqModes.CHANNEL_DATA],
            ["receiver", "port 4660", "rawdata", "burstchannel"],
        ),
    ],
)
# pylint: disable-next=too-many-arguments
def test_the_library_receiver_starts_only_for_modes_that_need_it(
    correlator_package: types.SimpleNamespace,
    daq: DaqReceiver,
    monkeypatch: pytest.MonkeyPatch,
    implementation: str,
    modes: list[DaqModes],
    expected: list[str],
) -> None:
    """
    Test that the receiver starts once, before the consumers, or not at all.

    :param correlator_package: the fake ska_low_mccs_correlator package.
    :param daq: the DaqReceiver under test.
    :param monkeypatch: the pytest monkeypatch fixture.
    :param implementation: the implementation of the TC correlator.
    :param modes: the modes to start.
    :param expected: the calls to the DAQ library, in order.
    """
    success = daq.Result.Success
    calls: list[str] = []

    def _record(name: str, result: Any) -> Any:
        calls.append(name)
        return result

    # The DAQ library, which the unit tests do not have
    monkeypatch.setattr(
        daq, "_call_start_receiver", lambda *_: _record("receiver", success.value)
    )
    monkeypatch.setattr(
        daq,
        "_call_add_receiver_port",
        lambda port: _record(f"port {port}", success.value),
    )
    monkeypatch.setattr(
        daq, "_start_consumer", lambda name, *_, **__: _record(name, success)
    )
    monkeypatch.setattr(daq, "_stop_consumer", lambda _: success)
    monkeypatch.setattr(daq, "_call_stop_receiver", lambda: success.value)

    daq.populate_configuration(
        {"tc_correlator_implementation": implementation, "receiver_ports": [4660]}
    )
    # The second round shows that stop_daq lets the receiver start again
    for _ in range(2):
        daq.start_daq(modes)
        assert calls == expected
        daq.stop_daq()
        calls.clear()


def test_tc_correlator_implementation_must_be_known(daq: DaqReceiver) -> None:
    """
    Test that a wrong implementation leaves the configuration as it was.

    :param daq: the DaqReceiver under test.
    """
    with pytest.raises(Exception, match="must be daq or gpu, not xgpu"):
        daq.populate_configuration({"tc_correlator_implementation": "xgpu"})
    assert daq.get_configuration()["tc_correlator_implementation"] == "daq"
