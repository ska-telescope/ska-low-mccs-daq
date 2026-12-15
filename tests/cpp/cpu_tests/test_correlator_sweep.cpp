#include <gtest/gtest.h>
#include "DoubleBuffer.h"

#include <cstdint>
#include <vector>

namespace {

// A burst sweep as the TPMs send it. Every stream (tile and FPGA) starts its
// heap counter at 0 and counts on across the channels, so packet j of channel k
// has counter k * PACKETS_PER_CHANNEL + j. Each stream carries one antenna here.
constexpr uint32_t SAMPLES_PER_PACKET = 16;
constexpr uint32_t PACKETS_PER_CHANNEL = 7;
constexpr uint32_t NOF_SAMPLES = SAMPLES_PER_PACKET * PACKETS_PER_CHANNEL;
constexpr uint16_t NOF_TILES = 16;
constexpr uint16_t NOF_STREAMS = NOF_TILES * 2;
constexpr uint8_t NOF_POLS = 2;
constexpr uint16_t FIRST_CHANNEL = 64;
constexpr uint8_t NOF_CHANNELS = 3;

class SweepTest : public ::testing::Test
{
protected:
    // One buffer per channel, so the next sweep starts in a released buffer
    DoubleBuffer buffer{NOF_STREAMS, NOF_SAMPLES, NOF_POLS, /*nbuffers=*/NOF_CHANNELS};

    // Send one packet the way the correlator consumers do. Its samples hold its
    // channel number, so a buffer shows which channels it received.
    void send(uint16_t tile, uint8_t fpga, uint32_t counter)
    {
        uint16_t channel = FIRST_CHANNEL + counter / PACKETS_PER_CHANNEL;
        std::vector<uint16_t> payload(SAMPLES_PER_PACKET * NOF_POLS, channel);
        uint32_t index = counter % PACKETS_PER_CHANNEL;
        buffer.write_data_single_channel(tile * 2 + fpga, 1, channel, index,
                                         SAMPLES_PER_PACKET, payload.data(),
                                         1000.0 + counter * SAMPLES_PER_PACKET * 1.08e-6,
                                         static_cast<uint8_t>(tile), /*station_id=*/1);
    }

    // Send the sweep, every stream's packet for one counter before the next
    // counter. The first `lost` packets of every stream never arrive.
    void send_sweep(uint32_t lost = 0)
    {
        for (uint32_t counter = lost; counter < NOF_CHANNELS * PACKETS_PER_CHANNEL; ++counter)
            for (uint16_t tile = 0; tile < NOF_TILES; ++tile)
                for (uint8_t fpga = 0; fpga < 2; ++fpga)
                    send(tile, fpga, counter);
        buffer.finish_write();
    }

    // Check the next integration holds only its own channel, with `packets`
    // packets from each stream.
    void expect_integration(uint16_t channel, uint32_t packets)
    {
        Buffer *integration = buffer.read_buffer();
        ASSERT_NE(integration, nullptr);
        EXPECT_EQ(integration->channel, channel);
        EXPECT_EQ(integration->nof_packets, packets * NOF_STREAMS);
        EXPECT_EQ(integration->read_samples, packets * SAMPLES_PER_PACKET);
        uint32_t first_sample = (PACKETS_PER_CHANNEL - packets) * SAMPLES_PER_PACKET;
        for (uint32_t sample = first_sample; sample < NOF_SAMPLES; ++sample)
            for (uint16_t stream = 0; stream < NOF_STREAMS; ++stream)
                for (uint8_t pol = 0; pol < NOF_POLS; ++pol)
                    ASSERT_EQ(integration->data[(sample * NOF_STREAMS + stream) * NOF_POLS + pol],
                              channel)
                        << "sample " << sample << " stream " << stream;
        buffer.release_buffer();
    }
};

} // namespace

// Every tile's FPGA 0 sends counter 0 at the start of the sweep. Each
// integration must still hold exactly one channel.
TEST_F(SweepTest, FullStationSweepFillsOneChannelPerIntegration)
{
    send_sweep();
    for (int k = 0; k < NOF_CHANNELS; ++k)
        expect_integration(FIRST_CHANNEL + k, PACKETS_PER_CHANNEL);
    EXPECT_EQ(buffer.read_buffer(), nullptr);
}

// Packets lost at the start of the sweep leave a gap in the first integration
// and move no packet into another channel's integration.
TEST_F(SweepTest, StartLossKeepsChannelsApart)
{
    send_sweep(/*lost=*/3);
    expect_integration(FIRST_CHANNEL, PACKETS_PER_CHANNEL - 3);
    for (int k = 1; k < NOF_CHANNELS; ++k)
        expect_integration(FIRST_CHANNEL + k, PACKETS_PER_CHANNEL);
    EXPECT_EQ(buffer.read_buffer(), nullptr);
}

// After a stream ends, the producer moves to a released buffer. The next sweep
// must fill it, and not send every packet to the buffer before it.
TEST_F(SweepTest, NextSweepFillsReleasedBuffers)
{
    send_sweep();
    for (int k = 0; k < NOF_CHANNELS; ++k)
        expect_integration(FIRST_CHANNEL + k, PACKETS_PER_CHANNEL);

    send_sweep();
    for (int k = 0; k < NOF_CHANNELS; ++k)
        expect_integration(FIRST_CHANNEL + k, PACKETS_PER_CHANNEL);
}
