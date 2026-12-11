# -*- coding: utf-8 -*-
#
# This file is part of the SKA Low MCCS project
#
#
# Distributed under the terms of the BSD 3-clause new license.
# See LICENSE for more info.
# pylint: disable=too-many-lines
"""This module contains the tests of the daq receiver device."""

from __future__ import annotations

import gc
import json
import time
import unittest.mock
from time import sleep
from typing import Any, Callable, Iterator, Type, Union

import numpy as np
import pytest
import pytest_mock
import tango
from ska_control_model import AdminMode, HealthState, ResultCode, TaskStatus
from ska_tango_base.base import TaskCallbackType
from ska_tango_testing.mock.placeholders import Anything
from ska_tango_testing.mock.tango import MockTangoEventCallbackGroup
from tango.server import Device, command

from ska_low_mccs_daq import MccsDaqReceiver
from ska_low_mccs_daq.daq_receiver.daq_simulator import convert_daq_modes
from ska_low_mccs_daq.pydaq.daq_receiver_interface import DaqModes
from tests.functional.conftest import (
    poll_until_consumers_running,
    poll_until_consumers_stopped,
    verify_bandpass_state,
)
from tests.harness import SpsTangoTestHarness, SpsTangoTestHarnessContext
from tests.test_tools import (
    assert_against_lrc_finished,
    execute_lrc_to_completion,
    wait_for_condition,
)

# TODO: [MCCS-1211] Workaround for ska-tango-testing bug.
gc.disable()


@pytest.fixture(name="device_under_test")
def device_under_test_fixture(
    test_context: SpsTangoTestHarnessContext,
) -> tango.DeviceProxy:
    """
    Fixture that returns the device under test.

    :param test_context: the context in which the tests are running.

    :return: the device under test
    """
    return test_context.get_daq_device()


class TestMccsDaqReceiver:
    """Test class for MccsDaqReceiver tests."""

    def test_healthState(
        self: TestMccsDaqReceiver,
        device_under_test: tango.DeviceProxy,
        change_event_callbacks: MockTangoEventCallbackGroup,
    ) -> None:
        """
        Test for healthState.

        :param device_under_test: fixture that provides a
            :py:class:`tango.DeviceProxy` to the device under test, in a
            :py:class:`tango.test_context.DeviceTestContext`.
        :param change_event_callbacks: group of Tango change event
            callback with asynchrony support
        """
        device_under_test.subscribe_event(
            "healthState",
            tango.EventType.CHANGE_EVENT,
            change_event_callbacks["healthState"],
        )
        change_event_callbacks.assert_change_event("healthState", HealthState.UNKNOWN)
        assert device_under_test.healthState == HealthState.UNKNOWN

    @pytest.mark.parametrize(
        "modes_to_start, expected_consumers, daq_interface, daq_ports, daq_ip",
        [
            (
                "DaqModes.INTEGRATED_CHANNEL_DATA",
                [DaqModes.INTEGRATED_CHANNEL_DATA],
                "eth0",
                [4567],
                "123.456.789.000",
            ),
            (
                "DaqModes.ANTENNA_BUFFER, DaqModes.RAW_DATA",
                [DaqModes.ANTENNA_BUFFER, DaqModes.RAW_DATA],
                "eth0",
                [9873, 4952],
                "098.765.432.111",
            ),
        ],
    )
    # pylint: disable=too-many-arguments
    def test_status(
        self: TestMccsDaqReceiver,
        device_under_test: tango.DeviceProxy,
        modes_to_start: str,
        expected_consumers: list[DaqModes],
        daq_interface: str,
        daq_ports: list[int],
        daq_ip: str,
        change_event_callbacks: MockTangoEventCallbackGroup,
    ) -> None:
        """
        Test for DaqStatus.

        Here we configure DAQ with some non-default settings and then
            call DaqStatus to check that it reports the correct info.

        :param modes_to_start: A comma separated list of consumers/DaqModes to start.
        :param expected_consumers: A list of DaqModes
            representing the consumers to start.
        :param daq_interface: The interface for daq to listen on.
        :param daq_ports: A list of ports for daq to listen on.
        :param daq_ip: The ip address of daq.
        :param device_under_test: fixture that provides a
            :py:class:`tango.DeviceProxy` to the device under test, in a
            :py:class:`tango.test_context.DeviceTestContext`.
        :param change_event_callbacks: group of Tango change event callbacks
            with asynchony support.
        """
        device_under_test.subscribe_event(
            "healthState",
            tango.EventType.CHANGE_EVENT,
            change_event_callbacks["healthState"],
        )
        change_event_callbacks["healthState"].assert_change_event(HealthState.UNKNOWN)
        # Set adminMode so we can control device.
        device_under_test.adminMode = AdminMode.ONLINE
        device_under_test.subscribe_event(
            "state",
            tango.EventType.CHANGE_EVENT,
            change_event_callbacks["state"],
        )
        change_event_callbacks["state"].assert_change_event(
            tango.DevState.ON, consume_nonmatches=True, lookahead=5
        )
        change_event_callbacks["healthState"].assert_change_event(
            HealthState.OK, consume_nonmatches=True, lookahead=5
        )

        # Configure.
        daq_config = {
            "receiver_ports": daq_ports,
            "receiver_interface": daq_interface,
            "receiver_ip": daq_ip,
        }
        device_under_test.Configure(json.dumps(daq_config))
        # Start a consumer to check with DaqStatus.
        execute_lrc_to_completion(
            device_under_test,
            "Start",
            json.dumps({"modes_to_start": modes_to_start}),
        )

        # Check status.
        status = json.loads(device_under_test.DaqStatus())
        # Check the consumers we specified to run are in this list.
        assert status["Running Consumers"] == [
            [consumer.name, consumer.value] for consumer in expected_consumers
        ]
        # Check it reports we're listening on the interface we chose.
        assert status["Receiver Interface"] == daq_interface
        # Check the IP is what we chose.
        assert status["Receiver IP"] == [daq_ip]

        for i, consumer in enumerate(expected_consumers):
            assert device_under_test.runningConsumers[i] == (
                consumer.name,
                str(consumer.value),
            )

        assert device_under_test.interfaceName == daq_interface

        assert all(device_under_test.receiverPorts == daq_config["receiver_ports"])

        assert device_under_test.receiverIP == daq_ip

        assert device_under_test.isBandpassMonitorRunning is not None

    @pytest.mark.parametrize(
        "daq_modes",
        ("DaqModes.CHANNEL_DATA, DaqModes.BEAM_DATA, DaqModes.RAW_DATA", "1, 2, 0"),
    )
    def test_start_stop_daq_device(
        self: TestMccsDaqReceiver,
        device_under_test: tango.DeviceProxy,
        daq_modes: str,
        change_event_callbacks: MockTangoEventCallbackGroup,
    ) -> None:
        """
        Test for Start().

        This tests that when we pass a valid string to the `Start`
        command that it is successfully parsed into the proper
        parameters so that `start_daq` can be called.

        :param device_under_test: fixture that provides a
            :py:class:`tango.DeviceProxy` to the device under test, in a
            :py:class:`tango.test_context.DeviceTestContext`.
        :param daq_modes: The DAQ consumers to start.
        :param change_event_callbacks: group of Tango change event
            callback with asynchrony support
        """
        device_under_test.adminMode = AdminMode.ONLINE
        assert device_under_test.adminMode == AdminMode.ONLINE
        device_under_test.subscribe_event(
            "state",
            tango.EventType.CHANGE_EVENT,
            change_event_callbacks["state"],
        )
        change_event_callbacks["state"].assert_change_event(
            tango.DevState.ON, consume_nonmatches=True, lookahead=5
        )

        start_args = json.dumps({"modes_to_start": f"{daq_modes}"})
        [result_code], [response] = device_under_test.Start(start_args)
        assert result_code == ResultCode.QUEUED
        assert "Start" in response

        # Convert to DaqModes and extract consumer name as a string.
        modes_to_check = []
        for daq_mode in convert_daq_modes(daq_modes):
            modes_to_check.append(str(daq_mode).rsplit(".", maxsplit=1)[-1])

        poll_until_consumers_running(
            device_under_test,
            modes_to_check,
        )
        running_consumers = json.loads(device_under_test.DaqStatus()).get(
            "Running Consumers"
        )
        # ---
        # Convert the expected DaqModes.
        expected_converted_daq_modes = convert_daq_modes(daq_modes)
        # Convert the running DaqModes after assembling into one string.
        running_daq_modes: str = ""
        for consumer in running_consumers:
            running_daq_modes += f"{consumer[0]},"
        running_daq_modes = running_daq_modes[0:-1]  # Strip trailing comma.
        actual_converted_daq_modes = convert_daq_modes(running_daq_modes)

        for consumer in expected_converted_daq_modes:
            # Match DaqMode.value
            assert consumer in actual_converted_daq_modes

        [result_code], [cmd_id] = device_under_test.Stop()
        assert result_code == ResultCode.QUEUED
        assert "Stop" == cmd_id.split("_")[-1]
        assert_against_lrc_finished(device_under_test, cmd_id, "COMPLETED")
        poll_until_consumers_stopped(device_under_test)

    @pytest.mark.parametrize(
        "polled",
        [
            pytest.param(True, id="polled"),
            pytest.param(False, id="not_polled"),
        ],
    )
    def test_lrc_attributes_are_cleared_when_commands_finish(
        self: TestMccsDaqReceiver,
        device_under_test: tango.DeviceProxy,
        polled: bool,
    ) -> None:
        """
        Test that a finished LRC leaves lrcQueue and lrcExecuting.

        Regression test for SKB-1443. When a command finishes, the LRC
        attributes ``lrcQueue`` and ``lrcExecuting`` are updated to an empty
        list. If the attribute is polled, that update used to fail and the
        attribute kept its previous value. The finished command then showed up
        in ``lrcQueue`` and ``lrcExecuting`` as well as ``lrcFinished``.

        The test runs with the LRC attributes polled and not polled. The
        not-polled case is the control: it passes without the fix, so a failure
        of the polled case is down to polling.

        :param device_under_test: fixture that provides a
            :py:class:`tango.DeviceProxy` to the device under test, in a
            :py:class:`tango.test_context.DeviceTestContext`.
        :param polled: whether to poll the LRC attributes.
        """
        lrc_attributes = ["lrcQueue", "lrcExecuting", "lrcFinished"]
        device_under_test.adminMode = AdminMode.ONLINE
        assert wait_for_condition(
            lambda: device_under_test.state() == tango.DevState.ON, timeout=10
        )
        if polled:
            for attribute in lrc_attributes:
                device_under_test.poll_attribute(attribute, 100)
        for attribute in lrc_attributes:
            assert device_under_test.is_attribute_polled(attribute) == polled

        try:
            start_args = json.dumps(
                {"modes_to_start": "DaqModes.INTEGRATED_CHANNEL_DATA"}
            )
            [_], [start_id] = device_under_test.Start(start_args)
            assert_against_lrc_finished(device_under_test, start_id, "COMPLETED")
            [_], [stop_id] = device_under_test.Stop()
            assert_against_lrc_finished(device_under_test, stop_id, "COMPLETED")

            # Both commands are finished. Allow time for the attributes to catch
            # up, then check that nothing is reported as queued or executing.
            wait_for_condition(
                lambda: not device_under_test.lrcQueue
                and not device_under_test.lrcExecuting,
                timeout=5,
            )
            finished_ids = [
                json.loads(lrc)["uid"] for lrc in device_under_test.lrcFinished
            ]
            queued = [json.loads(lrc)["uid"] for lrc in device_under_test.lrcQueue]
            executing = [
                json.loads(lrc)["uid"] for lrc in device_under_test.lrcExecuting
            ]

            assert start_id in finished_ids
            assert stop_id in finished_ids

            # The symptom in SKB-1443: a command that is in lrcFinished is also
            # still listed in lrcQueue or lrcExecuting.
            queued_but_finished = [uid for uid in queued if uid in finished_ids]
            executing_but_finished = [uid for uid in executing if uid in finished_ids]
            assert queued_but_finished == [], (
                f"Queued: {device_under_test.lrcQueue}, "
                f"Finished: {device_under_test.lrcFinished}"
            )
            assert executing_but_finished == [], (
                f"Executing: {device_under_test.lrcExecuting}, "
                f"Finished: {device_under_test.lrcFinished}"
            )

            # Nothing else should be left either: both commands have finished.
            assert queued == []
            assert executing == []
        finally:
            if polled:
                for attribute in lrc_attributes:
                    device_under_test.stop_poll_attribute(attribute)

    def test_daqLibrary(
        self: TestMccsDaqReceiver,
        device_under_test: tango.DeviceProxy,
    ) -> None:
        """
        Test that the daq library version can be called.

        :param device_under_test: fixture that provides a
            :py:class:`tango.DeviceProxy` to the device under test, in a
            :py:class:`tango.test_context.DeviceTestContext`.
        """
        # the value here is the same one defined in the simulator
        assert device_under_test.daqLibrary == "libaavsdaq.so"

    def test_get_data_rate(
        self: TestMccsDaqReceiver,
        device_under_test: tango.DeviceProxy,
        change_event_callbacks: MockTangoEventCallbackGroup,
    ) -> None:
        """
        Test that we can get the data rate from the DAQ server.

        :param device_under_test: fixture that provides a
            :py:class:`tango.DeviceProxy` to the device under test, in a
            :py:class:`tango.test_context.DeviceTestContext`.
        :param change_event_callbacks: group of Tango change event
            callback with asynchrony support
        """
        device_under_test.adminMode = AdminMode.ONLINE
        assert device_under_test.adminMode == AdminMode.ONLINE
        device_under_test.subscribe_event(
            "state",
            tango.EventType.CHANGE_EVENT,
            change_event_callbacks["state"],
        )
        change_event_callbacks["state"].assert_change_event(
            tango.DevState.ON, consume_nonmatches=True, lookahead=5
        )
        time.sleep(2)  # Allow some time for data rate to be calculated.
        assert device_under_test.dataRate == pytest.approx(1.0, rel=1e-1)

    def test_diagnostics(
        self: TestMccsDaqReceiver,
        device_under_test: tango.DeviceProxy,
        change_event_callbacks: MockTangoEventCallbackGroup,
    ) -> None:
        """
        Test that we can record diagnostics from the ringbuffer.

        :param device_under_test: fixture that provides a
            :py:class:`tango.DeviceProxy` to the device under test, in a
            :py:class:`tango.test_context.DeviceTestContext`.
        :param change_event_callbacks: group of Tango change event
            callback with asynchrony support
        """
        device_under_test.subscribe_event(
            "state",
            tango.EventType.CHANGE_EVENT,
            change_event_callbacks["state"],
        )
        change_event_callbacks["state"].assert_change_event(tango.DevState.DISABLE)
        device_under_test.subscribe_event(
            "healthState",
            tango.EventType.CHANGE_EVENT,
            change_event_callbacks["healthState"],
        )
        change_event_callbacks["healthState"].assert_change_event(HealthState.UNKNOWN)
        device_under_test.adminMode = AdminMode.ONLINE
        assert device_under_test.adminMode == AdminMode.ONLINE
        change_event_callbacks["state"].assert_change_event(tango.DevState.UNKNOWN)
        change_event_callbacks["state"].assert_change_event(tango.DevState.ON)
        change_event_callbacks["healthState"].assert_change_event(HealthState.OK)
        device_under_test.subscribe_event(
            "ringbufferoccupancy",
            tango.EventType.CHANGE_EVENT,
            change_event_callbacks["ringbuffer_occupancy"],
        )
        change_event_callbacks["ringbuffer_occupancy"].assert_change_event(0.0)
        device_under_test.subscribe_event(
            "lostpushes",
            tango.EventType.CHANGE_EVENT,
            change_event_callbacks["lost_pushes"],
        )
        change_event_callbacks["lost_pushes"].assert_change_event(0)
        device_under_test.start(json.dumps({"modes_to_start": "STATION_BEAM_DATA"}))
        change_event_callbacks["ringbuffer_occupancy"].assert_change_event(Anything)
        change_event_callbacks["lost_pushes"].assert_change_event(Anything)
        assert 0.0 <= device_under_test.ringbufferoccupancy <= 100.0
        if device_under_test.ringbufferoccupancy >= 90:
            assert device_under_test.lostpushes > 0
        else:
            assert device_under_test.lostpushes == 0
        device_under_test.stop()
        change_event_callbacks["ringbuffer_occupancy"].assert_change_event(
            0.0, lookahead=2
        )
        change_event_callbacks["lost_pushes"].assert_change_event(0, lookahead=2)


class TestPatchedDaq:
    """
    Test class for MccsDaqReceiver tests that patches the component manager.

    These are thin tests that simply test that commands invoked on the
    device are passed through to the component manager
    """

    @pytest.fixture(name="mock_component_manager")
    def mock_component_manager_fixture(
        self: TestPatchedDaq,
        mocker: pytest_mock.MockerFixture,
    ) -> unittest.mock.Mock:
        """
        Return a mock to be used as a component manager for the daq device.

        :param mocker: fixture that wraps the :py:mod:`unittest.mock`
            module

        :return: a mock to be used as a component manager for the daq
            device.
        """
        mock_component_manager = unittest.mock.Mock()
        mock_component_manager.start_daq.return_value = (ResultCode.OK, "Daq started")
        mock_component_manager.stop_daq.return_value = (ResultCode.OK, "Daq stopped")
        mock_component_manager.start_data_rate_monitor.return_value = (
            ResultCode.OK,
            "Data rate measurement started.",
        )
        mock_component_manager.stop_data_rate_monitor.return_value = (
            TaskStatus.QUEUED,
            "Task queued",
        )
        mock_component_manager.set_consumers_to_start.return_value = (
            ResultCode.OK,
            "SetConsumers command completed OK",
        )
        mock_component_manager.start_bandpass_monitor.return_value = (
            ResultCode.OK,
            "Mock bandpass monitor started.",
        )
        mock_component_manager.stop_bandpass_monitor.return_value = (
            ResultCode.OK,
            "Mock bandpass monitor stopping.",
        )

        def task_abort_event(invalue: Any) -> None:
            """
            Mock task abort event.

            :param invalue: a generic value
            """
            return

        def mock_task_executor(
            task: Callable,
            args: Any,
            kwargs: Any,
            is_cmd_allowed: bool,
            task_callback: TaskCallbackType,
        ) -> tuple[TaskStatus, str]:
            """
            Mock the task executor.

            :param task: the task to be run
            :param args: positional arguments to be passed to the task
            :param kwargs: keyword arguments to be passed to the task
            :param is_cmd_allowed: placeholder value
            :param task_callback: task callback to be passed to the task

            :returns: TaskStatus, message
            """
            task(task_callback, task_abort_event)
            return (TaskStatus.QUEUED, "Task submitted successfully")

        mock_executor = mocker.Mock()
        mock_executor.submit.side_effect = mock_task_executor
        mock_executor.max_queued_tasks = 10
        mock_executor.max_executing_tasks = 1
        mock_component_manager._task_executor = mock_executor
        mock_component_manager._dedicated_bandpass_daq = False
        mock_component_manager.get_status.side_effect = [
            {
                "Running Consumers": [[]],
                "Receiver Interface": "eth0",
                "Receiver IP": ["123.456.789.000"],
                "Bandpass Monitor": False,
            },
            {
                "Running Consumers": [["INTEGRATED_CHANNEL_DATA", 5]],
                "Receiver Interface": "eth0",
                "Receiver IP": ["123.456.789.000"],
                "Bandpass Monitor": False,
            },
            {
                "Running Consumers": [["INTEGRATED_CHANNEL_DATA", 5]],
                "Receiver Interface": "eth0",
                "Receiver IP": ["123.456.789.000"],
                "Bandpass Monitor": True,
            },
        ]
        # configuration = {
        #     "start_daq.return_value": ,
        #     "stop_daq.return_value": ,
        #     "_set_consumers_to_start.return_value": ,
        # }
        # mock_component_manager.configure_mock(**configuration)
        # Currently a check in base classes that causes an exception if attr is present.
        del mock_component_manager.abort_commands
        return mock_component_manager

    # pylint: disable = too-many-ancestors
    @pytest.fixture(name="device_class_under_test")
    def device_class_under_test_fixture(
        self,
        mock_component_manager: unittest.mock.Mock,
    ) -> type[Device] | str:
        """
        Return the device class under test.

        :param mock_component_manager: a mock to be injected into the
            tango device under test, to take the place of its component
            manager.

        :returns: the device class under test
        """

        class _PatchedDaqReceiver(MccsDaqReceiver):
            """
            A daq class that has had its component manager mocked out for testing.

            Also creates a command to expose the received data callback
            """

            def create_component_manager(self) -> unittest.mock.Mock:
                """
                Return a mock component manager instead of the usual one.

                :return: a mock component manager
                """
                return mock_component_manager

            @command(dtype_in="DevVarStringArray")
            def CallReceivedDataCallback(
                self: _PatchedDaqReceiver, input_data: tuple[str, str, str]
            ) -> None:
                """
                Call to the received data callback.

                :param input_data: the input data to the callback in json form.
                """
                self._received_data_callback(*input_data)

            @command(dtype_in="DevVarShortArray")
            def ReceiveBandpassData(
                self: _PatchedDaqReceiver,
                data: np.ndarray,
            ) -> None:
                """
                Call to the bandpass data callback.

                :param data: The data array containing the bandpass data for a station.
                """
                data = data.reshape(256, 512, 2)
                x_pol_bandpass = 10 * np.log10(data[:, :, 0])
                x_pol_bandpass[np.isneginf(x_pol_bandpass)] = 0.0
                y_pol_bandpass = 10 * np.log10(data[:, :, 1])
                y_pol_bandpass[np.isneginf(y_pol_bandpass)] = 0.0
                self._component_state_callback(
                    x_bandpass=x_pol_bandpass,
                    y_bandpass=y_pol_bandpass,
                    raw_y_bandpass=data[:, :, 1],
                    raw_x_bandpass=data[:, :, 0],
                    bandpass_timestamp=time.time(),
                )

            @command(dtype_in="DevBoolean")
            def SetBandpassDaq(self: _PatchedDaqReceiver, value: bool) -> None:
                """
                Set the bandpass DAQ.

                :param value: the value to set the bandpass DAQ to.
                """
                self.BandpassDaq = value
                assert self.BandpassDaq == value
                self.component_manager._dedicated_bandpass_daq = value
                assert self.component_manager._dedicated_bandpass_daq == value

        return _PatchedDaqReceiver

    @pytest.fixture(name="test_context")
    def test_context_fixture(
        self: TestPatchedDaq,
        device_class_under_test: Type[MccsDaqReceiver] | str,
        daq_id: int,
    ) -> Iterator[SpsTangoTestHarnessContext]:
        """
        Yield a tango harness against which to run tests of the deployment.

        :param device_class_under_test: class or name of the Tango
            device to be included in this test context.
        :param daq_id: the ID number of the DAQ receiver.

        :yields: a test harness context.
        """
        test_harness = SpsTangoTestHarness()
        test_harness.set_lmc_daq_device(
            daq_id, address=None, device_class=device_class_under_test
        )  # dynamically get DAQ address
        with test_harness as test_context:
            yield test_context

    @pytest.mark.parametrize(
        "input_data, result",
        [
            (
                (
                    "burst_raw",
                    "file_name",
                    json.dumps(
                        {"channel_id": 1, "station_id": 2, "additional_info": 0}
                    ),
                ),
                {
                    "data_mode": "burst_raw",
                    "file_name": "file_name",
                    "tile": 0,
                    "metadata": {
                        "channel_id": 1,
                        "station_id": 2,
                        "additional_info": 0,
                    },
                },
            ),
            (
                (
                    "cont_channel",
                    "file_name",
                    json.dumps({"additional_info": 1}),
                ),
                {
                    "data_mode": "cont_channel",
                    "file_name": "file_name",
                    "tile": 1,
                    "metadata": {"additional_info": 1},
                },
            ),
            (
                (
                    "integrated_channel",
                    "file_name",
                    json.dumps({"additional_info": 2}),
                ),
                {
                    "data_mode": "integrated_channel",
                    "file_name": "file_name",
                    "tile": 2,
                    "metadata": {"additional_info": 2},
                },
            ),
            (
                (
                    "burst_channel",
                    "file_name",
                    json.dumps({"additional_info": 3}),
                ),
                {
                    "data_mode": "burst_channel",
                    "file_name": "file_name",
                    "tile": 3,
                    "metadata": {"additional_info": 3},
                },
            ),
            (
                (
                    "burst_beam",
                    "file_name",
                    json.dumps({"additional_info": 4}),
                ),
                {
                    "data_mode": "burst_beam",
                    "file_name": "file_name",
                    "tile": 4,
                    "metadata": {"additional_info": 4},
                },
            ),
            (
                (
                    "integrated_beam",
                    "file_name",
                    json.dumps({"additional_info": 5}),
                ),
                {
                    "data_mode": "integrated_beam",
                    "file_name": "file_name",
                    "tile": 5,
                    "metadata": {"additional_info": 5},
                },
            ),
            (
                (
                    "station",
                    "file_name",
                    json.dumps({"additional_info": 512}),
                ),
                {
                    "data_mode": "station",
                    "file_name": "file_name",
                    "amount_of_data": 512,
                    "metadata": {"additional_info": 512},
                },
            ),
            (
                (
                    "correlator",
                    "file_name",
                    json.dumps({}),
                ),
                {
                    "data_mode": "correlator",
                    "file_name": "file_name",
                    "metadata": {},
                },
            ),
            (
                (
                    "antenna_buffer",
                    "file_name",
                    json.dumps(
                        {
                            "additional_info": 8,
                            "dataset_root": None,
                            "n_antennas": 8,
                            "n_pols": 2,
                            "n_beams": 1,
                            "tile_id": 4,
                            "n_chans": 512,
                            "n_samples": 32,
                            "n_blocks": 1,
                            "written_samples": 32,
                            "timestamp": "1691063930",
                            "date_time": "2023-08-03 12:58:14.442114",
                            "data_type": "channel",
                            "n_baselines": 1,
                            "n_stokes": 1,
                            "channel_id": 2,
                            "station_id": 3,
                            "tsamp": 0,
                        }
                    ),
                ),
                {
                    "data_mode": "antenna_buffer",
                    "file_name": "file_name",
                    "tile": 8,
                    "metadata": {
                        "additional_info": 8,
                        "dataset_root": None,
                        "n_antennas": 8,
                        "n_pols": 2,
                        "n_beams": 1,
                        "tile_id": 4,
                        "n_chans": 512,
                        "n_samples": 32,
                        "n_blocks": 1,
                        "written_samples": 32,
                        "timestamp": "1691063930",
                        "date_time": "2023-08-03 12:58:14.442114",
                        "data_type": "channel",
                        "n_baselines": 1,
                        "n_stokes": 1,
                        "channel_id": 2,
                        "station_id": 3,
                        "tsamp": 0,
                    },
                },
            ),
        ],
    )
    def test_received_data_callback(
        self: TestPatchedDaq,
        device_under_test: tango.DeviceProxy,
        change_event_callbacks: MockTangoEventCallbackGroup,
        input_data: tuple[str, str, str],
        result: dict[str, Union[str, int]],
    ) -> None:
        """
        Test the received data callback.

        :param device_under_test: fixture that provides a
            :py:class:`tango.DeviceProxy` to the device under test, in a
            :py:class:`tango.test_context.DeviceTestContext`.
        :param change_event_callbacks: group of Tango change event
            callback with asynchrony support.
        :param input_data: the data to pass to the callback.
        :param result: the expected data that the change event is to be
            called with.
        """
        device_under_test.subscribe_event(
            "dataReceivedResult",
            tango.EventType.CHANGE_EVENT,
            change_event_callbacks["dataReceivedResult"],
        )
        change_event_callbacks.assert_change_event("dataReceivedResult", ("", ""))
        assert device_under_test.dataReceivedResult == ("", "")

        device_under_test.CallReceivedDataCallback(input_data)
        change_event_callbacks.assert_change_event(
            "dataReceivedResult", (input_data[0], Anything)
        )
        assert result == json.loads(device_under_test.dataReceivedResult[1])

    @pytest.mark.parametrize(
        ("consumer_list"),
        (
            "DaqModes.RAW_DATA",
            "DaqModes.CHANNEL_DATA",
            "DaqModes.BEAM_DATA",
            "DaqModes.CONTINUOUS_CHANNEL_DATA",
            "DaqModes.INTEGRATED_BEAM_DATA",
            "DaqModes.INTEGRATED_CHANNEL_DATA",
            "DaqModes.STATION_BEAM_DATA",
            "DaqModes.CORRELATOR_DATA",
            "DaqModes.ANTENNA_BUFFER",
            "DaqModes.INTEGRATED_BEAM_DATA,ANTENNA_BUFFER, BEAM_DATA,",
        ),
    )
    def test_set_consumers_device(
        self: TestPatchedDaq,
        device_under_test: tango.DeviceProxy,
        mock_component_manager: unittest.mock.Mock,
        consumer_list: str,
    ) -> None:
        """
        Test for SetConsumers().

        This tests that when we pass a valid string to the `SetConsumers`
        command that it is successfully passed to the component manager.

        :param device_under_test: fixture that provides a
            :py:class:`tango.DeviceProxy` to the device under test, in a
            :py:class:`tango.test_context.DeviceTestContext`.
        :param mock_component_manager: a mock component manager that has
            been patched into the device under test
        :param consumer_list: A comma separated list of consumers to start.
        """
        [result_code], [response] = device_under_test.SetConsumers(consumer_list)
        assert result_code == ResultCode.OK
        assert response == "SetConsumers command completed OK"

        # Get the args for the next call to set consumers and assert
        # it's what we expect.
        call_args = mock_component_manager.set_consumers_to_start.call_args
        assert call_args.args[0] == consumer_list

    def test_start_stop_bandpass_device(
        self: TestPatchedDaq,
        device_under_test: tango.DeviceProxy,
        mock_component_manager: unittest.mock.Mock,
    ) -> None:
        """
        Test for StartBandpassMonitor().

        This tests that when we pass a string to the `StartBandpassMonitor`
        command that it is successfully passed into the
        component manager

        :param device_under_test: fixture that provides a
            :py:class:`tango.DeviceProxy` to the device under test, in a
            :py:class:`tango.test_context.DeviceTestContext`.
        :param mock_component_manager: a mock component manager that has
            been patched into the device under test
        """
        device_under_test.adminMode = AdminMode.ONLINE
        assert device_under_test.adminMode == AdminMode.ONLINE
        sleep(0.1)

        # Call start_bandpass
        mock_component_manager._monitoring_bandpass = False
        [result_code], _ = device_under_test.StartBandpassMonitor()
        assert result_code == ResultCode.QUEUED
        _ = mock_component_manager.start_bandpass_monitor.assert_called_once()
        _ = device_under_test.StopBandpassMonitor()
        _ = mock_component_manager.stop_bandpass_monitor.assert_called_once()

    def test_start_stop_data_rate_monitor(
        self: TestPatchedDaq,
        device_under_test: tango.DeviceProxy,
        mock_component_manager: unittest.mock.Mock,
    ) -> None:
        """
        Test for StartDataRateMonitor() and StopDataRateMonitor().

        This tests that when we pass an interval to the `StartDataRateMonitor`
        command that it is successfully passed into the
        component manager

        :param device_under_test: fixture that provides a
            :py:class:`tango.DeviceProxy` to the device under test, in a
            :py:class:`tango.test_context.DeviceTestContext`.
        :param mock_component_manager: a mock component manager that has
            been patched into the device under test
        """
        device_under_test.adminMode = AdminMode.ONLINE
        assert device_under_test.adminMode == AdminMode.ONLINE
        sleep(0.1)

        _ = device_under_test.StartDataRateMonitor(1)
        call_args = mock_component_manager.start_data_rate_monitor.call_args
        # A bit clunky but it gets padded with command IDs etc.
        assert call_args[0][0] == 1

        _ = device_under_test.StopDataRateMonitor()

        mock_component_manager.stop_data_rate_monitor.assert_called_once()

    def test_auto_start_bandpass_device(
        self: TestPatchedDaq,
        device_under_test: tango.DeviceProxy,
        mock_component_manager: unittest.mock.Mock,
    ) -> None:
        """
        Test for StartBandpassMonitor().

        Tests that when a Daq device is marked as a bandpass daq that it
        automatically starts bandpass monitoring. Weak test.

        :param device_under_test: fixture that provides a
            :py:class:`tango.DeviceProxy` to the device under test, in a
            :py:class:`tango.test_context.DeviceTestContext`.
        :param mock_component_manager: a mock component manager that has
            been patched into the device under test
        """
        device_under_test.SetBandpassDaq(True)
        device_under_test.adminMode = AdminMode.ONLINE
        assert device_under_test.adminMode == AdminMode.ONLINE
        # Wait for integrated channel consumer to start.
        poll_until_consumers_running(
            device_under_test,
            [str(DaqModes.INTEGRATED_CHANNEL_DATA).rsplit(".", maxsplit=1)[-1]],
        )
        # Wait for bandpass monitor to start.
        verify_bandpass_state(device_under_test, True)

    # pylint: disable=too-many-locals
    def test_receive_bandpass_data_callback(
        self: TestPatchedDaq,
        device_under_test: tango.DeviceProxy,
        change_event_callbacks: MockTangoEventCallbackGroup,
    ) -> None:
        """
        Test we get expected change/archive events for bandpass attributes.

        Lots of jank in here to deal with the fact `assert_change_event`
        doesn't play well with `np.ndarray`.

        We also test that the change/archive event timing are exactly the same.

        :param device_under_test: fixture that provides a
            :py:class:`tango.DeviceProxy` to the device under test, in a
            :py:class:`tango.test_context.DeviceTestContext`.
        :param change_event_callbacks: group of Tango change event
            callback with asynchrony support.
        """
        device_under_test.adminMode = AdminMode.ONLINE
        assert device_under_test.adminMode == AdminMode.ONLINE
        raw_x_pol_bandpass = np.zeros(shape=(256, 512), dtype=int)
        raw_y_pol_bandpass = np.zeros(shape=(256, 512), dtype=int)
        x_pol_bandpass = np.zeros(shape=(256, 512), dtype=float)
        y_pol_bandpass = np.zeros(shape=(256, 512), dtype=float)

        for attribute in [
            "rawXPolBandpass",
            "rawYPolBandpass",
            "xPolBandpass",
            "yPolBandpass",
        ]:
            device_under_test.subscribe_event(
                attribute,
                tango.EventType.CHANGE_EVENT,
                change_event_callbacks[attribute],
            )
            device_under_test.subscribe_event(
                attribute,
                tango.EventType.ARCHIVE_EVENT,
                change_event_callbacks["archive" + attribute],
            )
            received_change_bandpass = change_event_callbacks[
                attribute
            ]._callable._call_queue.get(timeout=5)
            received_archive_bandpass = change_event_callbacks[
                "archive" + attribute
            ]._callable._call_queue.get(timeout=5)
            # No bandpass has been received yet
            for event in (
                received_change_bandpass[1][0],
                received_archive_bandpass[1][0],
            ):
                assert event.attr_value is not None
                assert event.attr_value.quality == tango.AttrQuality.ATTR_INVALID
                assert event.attr_value.value is None

        raw_x_pol_bandpass[:, 128] = 1234
        raw_y_pol_bandpass[:, 511] = 1234
        x_pol_bandpass = 10 * np.log10(raw_x_pol_bandpass)
        y_pol_bandpass = 10 * np.log10(raw_y_pol_bandpass)
        x_pol_bandpass[np.isneginf(x_pol_bandpass)] = 0.0
        y_pol_bandpass[np.isneginf(y_pol_bandpass)] = 0.0
        device_under_test.ReceiveBandpassData(
            np.stack(
                [raw_x_pol_bandpass, raw_y_pol_bandpass],
                axis=-1,
            ).flatten()
        )
        received_change_events: dict[str, tuple[np.ndarray, tango.TimeVal]] = {}
        received_archive_events: dict[str, tuple[np.ndarray, tango.TimeVal]] = {}

        for attribute in [
            "xPolBandpass",
            "yPolBandpass",
            "rawXPolBandpass",
            "rawYPolBandpass",
        ]:

            _, received_change_bandpass, _ = change_event_callbacks[
                attribute
            ]._callable._call_queue.get(timeout=5)
            _, received_archive_bandpass, _ = change_event_callbacks[
                "archive" + attribute
            ]._callable._call_queue.get(timeout=5)
            received_change_events[attribute] = (
                received_change_bandpass[0].attr_value.value,
                received_change_bandpass[0].attr_value.time,
            )
            received_archive_events[attribute] = (
                received_archive_bandpass[0].attr_value.value,
                received_archive_bandpass[0].attr_value.time,
            )
        for attribute, expected_value in {
            "rawXPolBandpass": raw_x_pol_bandpass,
            "rawYPolBandpass": raw_y_pol_bandpass,
            "xPolBandpass": x_pol_bandpass,
            "yPolBandpass": y_pol_bandpass,
        }.items():
            received_change_value, received_change_time = received_change_events[
                attribute
            ]
            received_archive_value, received_archive_time = received_archive_events[
                attribute
            ]
            np.testing.assert_array_almost_equal(received_change_value, expected_value)
            np.testing.assert_array_almost_equal(
                getattr(device_under_test, attribute), expected_value
            )
            np.testing.assert_array_almost_equal(received_archive_value, expected_value)
            np.testing.assert_equal(
                received_archive_time.totime(), received_change_time.totime()
            )
            np.testing.assert_equal(
                device_under_test.read_attribute(attribute).time.totime(),
                received_change_time.totime(),
            )
