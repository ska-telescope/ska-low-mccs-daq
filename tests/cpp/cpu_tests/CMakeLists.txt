# CPU-only test targets. Built unconditionally - they need neither CUDA nor a GPU.
#
# Inherited from the parent scope: CDAQ_SRC, TEST_CPP_ROOT (spead_test_util.h),
# AAVS_DAQ_SRC and the aavsdaq / GTest::gtest_main targets.

# ── Integrated-channel (bandpass) consumer test ──────────────────────────────────
# Drives IntegratedChannelisedData's processPacket()/callback path against aavs-daq.
add_executable(test_integrated_channel
    test_integrated_channel.cpp
    ${CDAQ_SRC}/ChannelisedData.cpp
)
target_include_directories(test_integrated_channel BEFORE PRIVATE ${AAVS_DAQ_SRC})
target_link_libraries(test_integrated_channel PRIVATE GTest::gtest_main aavsdaq)
gtest_discover_tests(test_integrated_channel)

# ── Double buffer test ───────────────────────────────────────────────────────────
# The base DoubleBuffer needs no CUDA, so its station ID tracking is tested here.
add_executable(test_double_buffer
    test_double_buffer.cpp
    ${CDAQ_SRC}/DoubleBuffer.cpp
)
target_include_directories(test_double_buffer BEFORE PRIVATE ${AAVS_DAQ_SRC})
target_link_libraries(test_double_buffer PRIVATE GTest::gtest_main aavsdaq)
gtest_discover_tests(test_double_buffer)

# ── Correlator sweep test ────────────────────────────────────────────────────────
# Feeds DoubleBuffer a burst sweep indexed as the correlator consumers do it,
# without the correlators themselves.
add_executable(test_correlator_sweep
    test_correlator_sweep.cpp
    ${CDAQ_SRC}/DoubleBuffer.cpp
)
target_include_directories(test_correlator_sweep BEFORE PRIVATE ${AAVS_DAQ_SRC})
target_link_libraries(test_correlator_sweep PRIVATE GTest::gtest_main aavsdaq)
gtest_discover_tests(test_correlator_sweep)

# ── Raw antenna data consumer test ───────────────────────────────────────────────
# Drives RawData's processPacket()/callback path for 8-bit and 16-bit samples.
add_executable(test_raw_data
    test_raw_data.cpp
    ${CDAQ_SRC}/RawData.cpp
)
target_include_directories(test_raw_data BEFORE PRIVATE ${AAVS_DAQ_SRC})
target_link_libraries(test_raw_data PRIVATE GTest::gtest_main aavsdaq)
gtest_discover_tests(test_raw_data)

# ── Consumer lifecycle test ──────────────────────────────────────────────────────
# Drives the aavs-daq C API (loadConsumer, initialiseConsumer) with fake consumers.
# ENABLE_EXPORTS lets loadConsumer find the fake consumer factories in the test
# executable by dlsym.
add_executable(test_consumer_lifecycle test_consumer_lifecycle.cpp)
target_include_directories(test_consumer_lifecycle BEFORE PRIVATE ${AAVS_DAQ_SRC})
target_link_libraries(test_consumer_lifecycle PRIVATE GTest::gtest_main aavsdaq)
set_target_properties(test_consumer_lifecycle PROPERTIES ENABLE_EXPORTS ON)
gtest_discover_tests(test_consumer_lifecycle)
