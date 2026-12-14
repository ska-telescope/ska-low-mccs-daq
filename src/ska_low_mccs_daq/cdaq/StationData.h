//
// Created by lessju on 24/11/17.
//

#ifndef AAVS_DAQ_STATIONDATA_H
#define AAVS_DAQ_STATIONDATA_H

// ----------------------- Station Data Container and Helpers ---------------------------------

#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <unordered_map>
#include <mutex>

#include "Utils.h"
#include "DAQ.h"

// Number of packet header slots kept in StationMetadata. Must match StationMetadata in pydaq.
constexpr int STATION_METADATA_SLOTS = 1024;

struct StationMetadata
{
    uint32_t nof_packets = 0;
    uint32_t nof_saturations = 0;
    uint64_t packet_count[STATION_METADATA_SLOTS];
    uint64_t payload_length=0;
    uint64_t scan_id[STATION_METADATA_SLOTS];
    uint16_t logical_channel_id[STATION_METADATA_SLOTS];
    uint16_t beam_id[STATION_METADATA_SLOTS];
    uint16_t frequency_id[STATION_METADATA_SLOTS];
    uint8_t substation_id[STATION_METADATA_SLOTS];
    uint8_t subarray_id[STATION_METADATA_SLOTS];
    uint16_t station_id;
};

/* This class implements a double buffering system */

// Represents a single buffer in the double (or more) buffering system
struct StationBuffer
{
    double     ref_time;      // The reference time of the second contained in the buffer
    uint64_t   index;         // Index to be used to determine buffer boundaries
    bool       ready;         // Specifies whether the buffer is ready to be processed
    uint32_t   nof_packets;   // Number of packets
    uint32_t   nof_saturations;   // Number of packets
    uint16_t   nof_channels;  // Number of channels in buffer
    uint32_t   nof_samples;   // Number of samples in buffer
    uint32_t   *read_samples;  //Number of actual samples per channel in the buffer
    double     *integrators;  // Integrators
    std::mutex *mutex;        // Mutex lock for this buffer
};

class StationDoubleBuffer
{
    // Structure of station data format
    typedef struct _complex8_t
    {
        char real;
        char imag;
    } complex8_t;

public:
    // Default constructor
    StationDoubleBuffer(uint16_t nof_channels, uint32_t nof_samples, uint8_t nof_pols, uint8_t nbuffers = 6);

    // Write data to buffer
    void write_data(uint16_t channel_id, uint32_t samples, uint64_t packet_counter,
                    uint16_t *data_ptr, double timestamp);

    // Read buffer
    StationBuffer* read_buffer();

    // Ready from buffer, mark as processed
    void release_buffer();

    // Clear double buffer
    void clear();

    // Tear down
    void tearDown();

    std::atomic<bool> process_constructor {false};

private:

    inline void process_data(int producer_index, uint16_t channel, uint32_t samples,
                             uint16_t *data_ptr, double timestamp);
    uint32_t get_abs(char value);

private:
    // The data structure which will hold the buffer elements
    StationBuffer *double_buffer;
    // Double buffer parameters
    uint32_t nof_samples;   // Total number of samples
    uint16_t nof_channels;  // Total number of channels
    uint8_t nof_pols;      // Number of polarisations
    uint8_t  nof_buffers; // Number of buffers in buffering system
    double inv_nof_samples;  // Inverse of number of samples

    // Producer and consumer pointers, specifying which buffer index to use
    // These are declared as volatile so tha they are not optimsed into registers
    volatile int producer;
    volatile int consumer;

    // Timing variables
    struct timespec tim, tim2;
};

// -----------------------------------------------------------------------------

// Class which implements a separate thread for persisting station data
class StationPersister: public RealTimeThread
{

public:
    // Class constructor
    explicit StationPersister(StationDoubleBuffer *double_buffer)
    { this -> double_buffer = double_buffer;
    }

    // Set callback (provided by CorrelatorData)
    void setCallback(DataCallbackDynamic callback)
    {
        this -> callback = callback;
    }

protected:

    // Main thread event loop
    void threadEntry() override;

private:
    // Pointer to double buffer
    StationDoubleBuffer *double_buffer;

    // Callback
    DataCallbackDynamic callback = nullptr;
};

// -----------------------------------------------------------------------------

// This class is responsible for consuming station beam SPEAD packets coming out of TPMs
class StationData: public DataConsumer
{
public:
    // Override setDataCallback
    void setCallback(DataCallbackDynamic callback) override;

    // Initialise consumer
    bool initialiseConsumer(json configuration) override;

protected:
    // Packet filtering function to be passed to network thread
    inline bool packetFilter(unsigned char* udp_packet) override;

    // Grab SPEAD packet from buffer and process
    bool processPacket() override;

    // Override cleanup method
    void cleanUp() override;

private:

    // Pointer to Double Buffer
    StationDoubleBuffer *double_buffer = nullptr;

    // Pointer to station persister
    StationPersister *persister = nullptr;

    // Internal book keeping
    int packet_index = 0;

    // Per-subarray rollover counters (keyed by subarray_id)
    std::unordered_map<uint8_t, unsigned long> subarray_rollover;
    std::unordered_map<uint8_t, unsigned long> subarray_ts_rollover;

    // Channel slot assigned to each configured subarray ID. Empty in single-subarray
    // (legacy) mode, where subarray_id is ignored and everything goes to slot 0.
    std::unordered_map<uint8_t, uint16_t> subarray_slots;

    // Data setup
    uint8_t  nof_pols      = 0;       // Number of polarisations
    uint16_t nof_channels  = 0;       // Number of channels per subarray
    uint16_t nof_subarrays = 1;       // Number of subarrays being received
    uint32_t nof_samples   = 0;       // Number of time samples
    bool     safe_callback = false;   // Whether to pause writing data during callback

};

// Expose class factory for birales
extern "C" DataConsumer *stationdata() { return new StationData; }

#endif //AAVS_DAQ_STATIONDATA_H
