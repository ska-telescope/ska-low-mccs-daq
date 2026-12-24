# Version History

## Unreleased

* [THORN-713] Added sphinx-last-updated-by-git and changelog to RtD
* [THORN-496] Remove the `StartDataRateMonitor` command from MccsDaqReceiver.
* Add the `GPU_CORRELATOR_DATA` DAQ mode (`gpu_correlator`). It runs the chunked GPU correlator of ska-low-mccs-correlator, from the `gpu-correlator` extra, with its own AF_PACKET receiver. It writes the same correlation files and attributes as `tc_correlator`, and logs to the device logger.
* Add the `tc_correlator_implementation` setting. With `gpu`, the `TC_CORRELATOR_DATA` mode runs the GPU correlator, so no other device needs a change. The default `daq` keeps the TCC consumer. `DaqStatus` gives the one that runs as `TC Correlator`.
* Add the `gpu_correlator_open_chunks` setting, which sets how late a packet can be for the GPU correlator.
* Start the receiver of the DAQ library in `start_daq`, and only for the modes that use it. With the GPU correlator alone, the kernel no longer gives each packet to two receivers. A receiver that cannot start now gives its error at the start of the DAQ, not at the initialisation.

## 10.2.3

* [JANUS-544] Add the unversioned `libnvrtc-builtins.so` link to the runtime image. cudawrappers, which the TCC correlator uses, loads the library by that name.
* [JANUS-544] Fix the TCC correlator in the slim runtime image. NVRTC could not find the CUDA headers, so the TCC consumer failed to start. The image now has the `/usr/local/cuda/include` link that TCC looks for.
* [JANUS-544] With `safe_callback` set, the station beam consumer no longer writes SPEAD header metadata during the callback, so the callback sees headers that match the data. The header index now advances only when a header is written.
* [JANUS-544] Fix an out-of-bounds write in the station beam consumer SPEAD metadata. The header index reached 1024, one past the end of the metadata arrays, which overwrote the first entry of the next field.
* [THORN-412] Migrate from Poetry to uv, with the ska-python-uv make targets and CI templates.
* [THORN-810] Use the MccsBaseDevice method publish_health for pushing health events.
* [THORN-810] Update ska-low-mccs-common to 4.11.0.
* [THORN-815] Use integer accumulators for each packet in the station beam consumer, so the compiler vectorises the loop.
* [THORN-824] Build a slim runtime image on the CUDA 11.8 base image. The devcontainer uses the `build` stage.
* [THORN-824] Make scapy and getmac dev dependencies.
* [THORN-824] Remove matplotlib (and with it pillow), filelock, pre-commit, gnupg and pip, which the DAQ does not use.
* [THORN-824] Update black to 26.10.1, pytest to 9.1.1, pytest-bdd to 9.0.1 and pylint to 4.1.4 to fix advisories.
* [THORN-357] `sonar-scan` now runs automatically on `main` only (manual elsewhere). Updated the SonarQube config.

## 10.2.2

* [THORN-809] Update aavs-daq to 1.2.2. This brings in https://bitbucket.org/aavslmc/aavs-daq/pull-requests/8. Before this fix, if a consumer failed to start, you had to kill the pod before you could try again.
* [THORN-809] Fix a ring buffer memory leak when the TCC consumer failed to start.
* [THORN-809] Fix the scan ID handling in the station consumers. They read the scan ID as 32 bits, but the SPEAD header item is 48 bits.
* [THORN-809] Add missing `break` statements to two SPEAD header item cases. Without them, the code for the next item also ran and wrote a wrong value into its field.
* [THORN-812] Update PyTango to 10.3.2.

## 10.2.1

* [THORN-806] Update RtD config so docs are built and published properly

## 10.2.0

* [THORN-808] Add the `receivingDataForStation` attribute. It shows the station IDs in the SPEAD headers of the received data, and the configured station ID. It goes to ALARM, and healthState goes to FAILED, when the DAQ receives data for a different station.

## 10.1.0

* [JANUS-487] Updated the DAQ to support the 51-bit LMC SPEAD header timestamp (ECP-260158). Backward compatibility is maintained, the DAQ can differentiate and decode the new format as well as the previous `sync time` and 40-bit `timestamp` format. 

## 10.0.2

* [SPRTS-1332] Update the Tensor-Core-Correlator to the latest master (13e1433). This includes the upstream fix for visibility overflows with i8 input.

## 10.0.1

* [SKB-1660] Update ska-low-mccs-common to 4.10.1. HealthRecorder now calls its health callback on every monitored attribute event, so Tango change detection decides which events to push.
* [SKB-1660] The DAQ receiver no longer logs a debug message on every health evaluation.
* [SKB-1663] Cache the bandpass acquisition timestamps together with the bandpass data.

## 10.0.0

* [THORN-746] Remove the legacy module-level DAQ API `ska_low_mccs_daq.pydaq.daq_receiver`. This is a breaking change for anyone importing it or running it as a script. Use the `DaqReceiver` class from `ska_low_mccs_daq.pydaq.daq_receiver_interface` instead.

## 9.0.3

* [THORN-773] Update base images. ska-python to 1.1.4, tango-dsconfig to 1.9.2, build-python-uv to 0.4.1.

## 9.0.2

* [LOW-2103] Update ska-tango-devices to 0.17.0. This version fixes per-device-server labels, allowing us to label station-specific K8s resources with their station name.
* [LOW-2103] Use CLUSTER_DOMAIN for aws migration.
* [THORN-752] Update CODEOWNERS.

## 9.0.1

* [THORN-614] Added tests using pcap replayer to ensure daq recieves packets.
* [THORN-748] Update dependencies.

## 9.0.0

* [SKB-1500] The station beam `nof_subarrays` configure option is replaced by `subarray_ids`, a list of the subarray IDs to receive (e.g. `[3, 4]`). This is a breaking change for anyone setting `nof_subarrays`.

## 8.0.0

* [THORN-689] Remove SkuidURL property from MccsDaqReceiver, we now use the python API and don't need to talk to an external service.
* [THORN-689] EB IDs are generated according to ADR-129 - BREAKING for regex checking on old EB ID.
* [THORN-689] Update PyTango 10.3.0->10.3.1
* [THORN-689] Update ska-tango-base 1.4.2->1.6.1, this comes with a breaking-ish change. The default healthstate is now FAILED until we read attributes.
* [THORN-606] Update the PCAP tests to pull from BAR in the CI rather than a locally checked in pcap. Eventually these files will get too large to check in, future PCAPs should be uploaded to BAR as a new version of ``ska-low-mccs-daq-test-data``

## 7.0.2

* [THORN-686] Pin CudaWrappers to 1.0.0 to fix TCC build vs CUDA 11. TCC always
pulls in latest main of CudaWrappers by default.

## 7.0.1

* [SKB-1471] Fix bandpasses being persisted 15s late, fix bandpass DAQ healthstate
* [SKB-1328] Restrict the `VerifyEvents` property to archive events only. Change events revert to their previous behaviour of always being pushed (detect=False).

## 7.0.0

* [THORN-648] Change build scripts such that TCC is build in cmakelists rather than the Dockerfile such that it can be easily used by users not using the Tango device. Breaking changes to people using the WITH_CORRELATOR option as that no longer links TCC, only xGPU.
* [THORN-610] Added a class to replay PCAP files
* [THORN-667] Fixed flaky PCAP test

## 6.4.1

* [SKB-1444] Undo TCC optimisations until such a point they can be fully verified on production.

## 6.4.0

* [THORN-644] Fix backward compatibility for integrated station beam multiple subarrays.
* [JANUS-433] Added safe_callback option to station beam DAQ mode
* [SKB-1328] A new `VerifyEvents` device property is added to set the value of [the `detect` parameter](https://tango-controls.readthedocs.io/projects/pytango/en/v10.3.0/api/server_api/attribute.html#tango.Attr.set_change_event) when declaring change and archive events using set_change_event and set_archive_event.
* [THORN-586] TC correlator now streams data to the GPU incrementally as packets arrive rather than waiting for a full integration, reducing peak GPU memory usage and overlapping H2D transfers with kernel execution.
  * New `nof_correlator_splits` configure option controls how many segments each integration is divided into for streaming. Defaults to `null` (auto-selected as the maximum useful value, ~4 MiB per split). When set, `nof_correlator_samples` must be divisible by this value and `nof_correlator_samples / nof_correlator_splits` must be divisible by 16.
  * New `nof_correlator_buffers` configure option controls the number of host-side double-buffer slots (default 4, minimum 2).
  * New `nof_correlator_active_tiles` configure option allows profiling with fewer TPMs than `nof_tiles` configured.

## 6.3.0

* [THORN-615] Integrated station beam DAQ mode now supports receiving data from multiple subarrays simultaneously.
  * Packets from different subarrays are separated using the `subarray_id` SPEAD field (1-based).
  * Channel data is packed contiguously per subarray: subarray 1 occupies channels `[0, nof_beam_channels)`, subarray 2 occupies `[nof_beam_channels, 2*nof_beam_channels)`, etc.
  * New `nof_subarrays` configuration parameter (default: `1`) controls how many subarrays to expect. All subarrays are written to a single output file.
* [SDR-1687] Upgrade to PyTango 10.3.0.

## 6.2.0

* [SPRTS-837] Bandpass events are now timestamped from the SPEAD packet timestamp rather than wall-clock time.
* [SPRTS-837] Integrated channel data is now persisted as soon as the last packet of an integration is received, rather than waiting for the first packet of the next integration.
* [SPRTS-837] Handle missed packets in the bandpass better. If a packet is missed for integration N, when integration N+1 comes in the partial set is persisted (then ignored by Tango), rather than adding the N+1 packet to integration N.
* [SPRTS-837] `integration_lookahead_cutoff` device property added to configure how far ahead  'a new integration' is defined.

## 6.1.1

* [THORN-562] Configure Sonarqube
* [THORN-566] Fix network monitoring for bandpass DAQ

## 6.1.0

* [THORN-437] Deprecated external bandpass loadbalancer.
  * Added a deprecated compatibility flag `bandpassLoadBalancer.enabled` for bandpass DAQ LoadBalancer Services. Default is `true` to preserve existing behaviour.
  * Added attribute `bandpassLoadBalancerEnabled` to indicate to indicate to other Tango devices which network to use.
  * New deployments should set it to `false` unless external LoadBalancer exposure is required, for example:

        helm_values:
          ska-low-mccs-daq:
            bandpassLoadBalancer:
              enabled: false

## 6.0.0

* [THORN-518] Fix integration issues with spshw.
  * Correct callback handling of bandpass vs non-bandpass mode. Sometimes these were being incorrectly assigned leading to exceptions.
  * Configuration item `bandpass` removed. We now pass a flag internally through `start_daq` to indicate whether we're starting up in bandpass mode or not (Default `False`). This avoids stale configuration issues.
  * BandpassMonitor startup will now automatically and unconditionally stop any running consumers before restarting the `INTEGRATED_CHANNEL` consumer with the correct callback.

## 5.3.8

* [THORN-518] Refactor `start_daq` to allow us to avoid calling daq_client directly.
Add check to `__take_network_snapshot` that `receiver_interface` is set, report 0 datarate when not set.
Update `ska-tango-devices` from 0.14.0 to 0.16.0

## 5.3.7

* [THORN-508] Fix DAQ healthstate with Init()
* [THORN-451] Remove deprecated command objects
* [THORN-428] Add DIFDoc tool for improved Tango interface documentation.

## 5.3.6

* [SKB-1136] Pipe station name through to DADA header in RawStationBeam mode.

## 5.3.5

* [THORN-461] Relax python constraint to <3.12

## 5.3.4

* [THORN-413] Update ska-tango-base to 1.4.2, PyTango to 10.1.3

## 5.3.3

* [JANUS-343] Fix segmentation faults and file descriptor errors in Raw Station Beam DAQ mode

## 5.3.2

* [SKB-1196] Stop the bandpasses falling over on reception of a partially populated bandpass.

## 5.3.1

* [SKB-1048] Update DAQ core ref for fix to lost_pushes reporting and segfaults around Stop()

## 5.3.0

* [JANUS-342] Add support for non default port to station beam DAQ mode
* [THORN-399] Upgrade ska-low-mccs-common to improve Tango error event log messages, which now include device and attribute name.

## 5.2.2

* [THORN-398] Fix bandpasses for a fully populated station.

## 5.2.1

* [THORN-387] Bandpasses are now pushed with the exact same time for archive and change events. Different attributes will still have slightly different times.

## 5.2.0

* [SKB-1171] Devices which fail to connect to their parent device for adminmode inheritance will now retry forever, however the device will go to alarm if the connection has been failing for the timeout length, the device will go to ALARM. The timeout length defaults to 120s however is configurable through the ParentConnectionTimeout device property.

## 5.1.0

* [LOW-1956] Update ska-tango-devices chart dependency to v0.14.0
* [THORN-380] Add raw{x,y}PolBandpass attributes for pushing uint16 bandpasses before decibelisation
* [SKB-1162] Refactored the bandpass monitor to no longer make/delete files which was the source of the memory leak.

## 5.0.1

* [JANUS-328] Support for Python3.12. Removed `__future__`, `future` and `past` imports which were required for Python2/3 intercompatibility, no longer necessary.

## 5.0.0

* [THORN-331] Daq.Stop() now correctly calls back with result= when done.
* Improvements to the continuous channel consumer by addressing floating-point precision loss and packet counter synchronisation issues, and upgraded memory allocation for better performance. This eliminates intermittent errors ("skipped packets") and ensures accurate data streaming, particularly over long observation periods.

## 4.5.0

* [SKB-1105] Removed code to reset the sampling time in the raw station beam mode which was causing incorrect timestamps in the DADA headers.
* [THORN-262] Add timeout to pytest configuration. This should be set to slightly less than the pipeline timeout so that test reports are generated before the job is killed.
* [SKB-1123] Fix TCC inversion of XY/YX stokes.
* [LOW-1804] Default MarkDone() tag to be a no-op.
* [SKB-1079] Cleanup. Ensure that we are not defining important cleanup information in init, this is executed after.

## 4.4.0

* [SKB-610] Add Station Name to hdf5 metadata. Add `StationName` and `StationId` properties to Daq to be set by templates. Update deploy submodule.

## 4.3.1

* [SKB-1090] Fixed issue related to buffer boundaries in the channelised continuous mode.
* [JANUS-257] Using the payload_length field from the header isntead of samples value for channelised metadata.

## 4.3.0

* [SPRTS-388] Update ringbuffer size for station beam data consumer.
* [THORN-247] Added a new correlator mode for the Tensor Core Correlator (<https://git.astron.nl/RD/tensor-core-correlator/-/tree/master>).
    It lives in a new DaqMode 'TC_CORRELATOR_DATA' and should be considered experimental for now.

## 4.2.0

* [JANUS-257] Fixed the order of fields in the AntennaBufferMetadata class to match with AntennaBuffer.h. Seperated the member variable nof_packets in ChaneelisedData.h from the
metadata field nof_packets. Added condition for calling back for only the tiles the DAQ has received data from for AntennaBuffer and Channelised modes.
* [THORN-259] Add attributes correlatorTimeUtil, relativeNofPacketsDiff, relativeNofSamplesDiff, lostPushRate for healthstatus calculation

## 4.1.2

* [JANUS-257] Fixed the type of subarray_id in the StationMetadata class to match with StationData.h
* [THORN-257] Added MarkDone() command
* [JANUS-273] Updated environment variable used in acquire_station_beam.cpp to align with other data modes
* [THORN-259] Implementation of alarms on Ringbuffer occupancy, which maps to healthstate via ADR-115.

## 4.1.1

* [JANUS-257] Deleted a space in a field name in BeamMetadata

## 4.1.0

* [JANUS-257] Added the SPEAD header metadata to the callbacks of RAW_DATA, BEAM_DATA, INTEGRATED_BEAM_DATA, STATION_BEAM_DATA, ANTENNA_BUFFER DAQ modes.
* [JANUS-257] Added channelised data SPEAD headers to callback as metadata.

## 4.0.0

* [THORN-172] The old two pod DAQ has been removed.

## 3.2.2

* [THORN-248] Update ska-low-mccs-common dependency.

## 3.2.1

* [LOW-1593] Eliminate dependency on bitnami images / charts

## 3.2.0

* [THORN-197] Add attributes nofPackets/bufferCount for raw station beam. Link up ringbufferOccupancy/lostPushes for raw station beam.

## 3.1.0

* [THORN-38] Added Raw station beam data consumer.
Known bug: If Daq is configured for a single channel and a channel > ~8 is chosen then a segfault is observed when receiving data. See `https://jira.skatelescope.org/browse/THORN-242`

## 3.0.2

* [SKB-996] Fix bug with x pol data in the station data consumer having a fake additional 1e-6 power values.
* [SKB-996] Fix bug with the bandpass DAQ loadbalancer not exposing port 4660 on UDP.

## 3.0.1

* [REL-2240] Moved back to STFC pipelines
* [THORN-235] Fix data callback attribute

## 3.0.0

* [SKB-490] Fix timestamps being all zeroes for integrated channel data by adding sampling time to ingest data call.
* [THORN-229] Fix StartBandpassMonitor internal command interface, reinstate necessary configuration checks.
* [THORN-196] Added attributes for the correlator mode: nofSamples, correlatorTimeTaken
* [THORN-203] The nofPackets attribute now works for integrated channel data.
* [THORN-178] Added attribute to expose aavsdaq library version
* [SKB-827] Fixed a memory leak in StationData.cpp. The DoubleBuffer was cleaning up the incorrect number of buffers.
* [SKB-827] Updated aavs-daq reference for fixes to the ringbuffer.
* [SPRTS-388] SIMD optimisations to station beam data mode to be more resiliant to bursty behaviour.
* [THORN-215] Add json validation to MccsDaq configure command.
* [THORN-180] Expose DaqStatus as attributes
* [THORN-233] Added documentation for new attributes
* [THORN-187] Added ringbuffer diagnostic attributes ringbufferOccupancy and lostPushes
* [THORN-185] Added interface monitoring points and station beam monitoring points

## 3.0.0-rc2

* [THORN-220] Add cleanup for component manager.

## 3.0.0-rc1

* [THORN-174] Update DaqComponentManager to talk to DaqReceiver. (DaqComponentManager -> DaqHandler -> DaqReceiver is now DaqComponentManager -> DaqRecevier)

## 2.1.0

* [THORN-217] Add method for fetching loadbalancer IP
* [THORN-170] Update Dockerfile to support a Tango device too. It remains backward compatible with the two-pod-daq.
* [THORN-215] Update configuration after writing.
* [THORN-171] Copy the DAQ tango device into ska-low-mccs-daq.

## 2.0.4

* [THORN-160] Re-add methods that were omitted during the repo reshuffle.

## 2.0.3

* [JANUS-153] Fix to typo in daq_receiver_interface

## 2.0.2

* [JANUS-146] Fix Error Message "AAVS_SOFTWARE_DIRECTORY not defined"

## 2.0.1

* [JANUS-142] Fixed imports in daq_plotter and daq_receiver required for CLI usage
* [SPRTS-260] Fixed issue with pydaq not locking hdf5 files introduced in bug fix AAVS-System release 2.1.4

## 2.0.0

* [THORN-110] Pull aavs-system code in to its new home. We now don't clone aavs-system and instead use the copied code when building the image. Changes should be transparent to users. Relax python version requirements.

## 1.0.2

* [THORN-97] Expose LoadBalancer IP through DaqStatus if loadbalancer is present

## 1.0.1

* [SKB-799] Pull fix in aavs system to DAQ

## 1.0.0

* [THORN-17] 1.0.0 release - all MCCS repos

## 0.10.0

* [THORN-12] Add methods/attributes to measure data rate over receiver interface.

## 0.9.2

* [SKB-705] DaqHandler to handle DAQ receiver restart gracefully while bandpass monitoring is active
* [THORN-35] Update CODEOWNERS.

## 0.9.1

* [SKB-610] Add StationID as a configuration option.

## 0.9.0

* [MCCS-2227] support SIGTERM in daq receivers so that Pods terminate gracefully
* [SKB-524] allow specifying memory limits for receivers
* [MCCS-2230] ensure that the receiver interface specified in environment variables is used by default
* [SKB-494] update aavs-system/pydaq to support the new SPEAD format

## 0.8.0

* [MCCS-2141] Update to ska-control-model 1.0.0

## 0.7.0

* [MCCS-2213] Reconfigure helmfile templates to pull configuration info from TelModel.
* [MCCS-2202] Allow to configure from an optional NAD.
* [MCCS-2191] Move static Daq properties from Tango device to backend.
* [SPRTS-224] Invert the interpretation of X and Y HDF5 file indices.
* [LOW-938] Add ska-low-deployment as `.deploy` submodule containing deployment templates.
* [MCCS-2189] Allow exposing Daq's data service as a LoadBalancer with external IP.
* [MCCS-2189] Deploy two daqs per station. One for calibration one for bandpasses.

## 0.6.2

* [MCCS-1883] Add bandpass monitor labels. Fix attribute size.
* [MCCS-1885] Introduce `cadence` as an argument to bandpass monitor.
* [MCCS-2046] Update Pyfabil and AAVS-System references.

## 0.6.1

* [MCCS-1940] Fix DAQ deployment bug

## 0.6.0

* [MCCS-1631] Add bandpass monitor.

## 0.5.0

* [LOW-580] Use a queue.SimpleQueue instead of a custom buffer
* [MCCS-1808] Propagate ADR-55 changes to daq-handler.
* [MCCS-1776] Add external daq instructions to ReadTheDocs.
* [MCCS-1706] Bug fix in json serialisation.
* [MCCS-1684] Remote platform specs

## 0.4.0

* [MCCS-1665, MCCS-1668] platform-dependent chart configurationrefactor
* [MCCS-1586] Allow the DaqHandler to expose received metadata
* [MCCS-1633, MCCS-1636] Docs theme updates
* [MCCS-1541, MCCS-1542] Correlator support
* [MCCS-1613] Add version logging to device init
* [MCCS-1355] Refactor to align with ska-tango-base ComponentManager
* [MCCS-1599, MCCS-1537, MCCS-1534, MCCS-1538, MCCS-1540] Refactor to move Tango device to ska-low-mccs-spshw, and use ska-low-mccs-daq-interface

## 0.3.0

* [MCCS-1510] chart rewrite with PVC support
* [MCCS-1502] Chart template fix
* [MCCS-1487] test harness
* [MCCS-1432] Add xray integration to mccs-daq repo
* [MCCS-1203] Proposed changes resulting from thin_slice_demo.
* [MCCS-1423] Update pyfabil and aavs-system version
* [MCCS-1347] Fix when DAQ connects to its DaqReceiver
* [MCCS-1310] dependency update

## 0.2.0

* MCCS-1326 Implement prototype gRPC solution for DAQ
* MCCS-1279 Pin Pyfabil and Daq versions
* MCCS-1194 Fix bug with DaqReceiver.Start
* MCCS-1083 Report Status of MccsDaqReceiver
* MCCS-1098 Add GetConfiguration command to DAQ

## 0.1.2

* update .gitlab-ci.yml

## 0.1.1

* MCCS-1177 add helm chart option

## 0.1.0

* LOW-379 Expose device configurations
* MCCS-1153 Add command to set default consumers to start.
* MCCS-1094 "Implement BDD test for DAQ configuration"
* MCCS-1152 Daq permissions workaround
* MCCS-1078 Move MccsDaqReceiver device into its own repo.

Initial release

* MCCS-1149 - initial creation
