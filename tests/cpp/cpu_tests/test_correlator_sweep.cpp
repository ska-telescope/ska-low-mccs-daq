#include <gtest/gtest.h>
#include "DoubleBuffer.h"

#include <cstdint>
#include <vector>

namespace {

// A burst sweep as the TPMs send it. Every stream (tile and FPGA) starts its
// packet counter at 0 and counts on across the channels, so packet j of channel
// k is at position k * PACKETS_PER_CHANNEL + j. Each stream carries one antenna.
constexpr uint32_t SAMPLES_PER_PACKET = 16;
constexpr uint32_t PACKETS_PER_CHANNEL = 7;
constexpr uint32_t NOF_SAMPLES = SAMPLES_PER_PACKET * PACKETS_PER_CHANNEL;
constexpr uint16_t NOF_TILES = 16;
constexpr uint16_t NOF_STREAMS = NOF_TILES * 2;
constexpr uint8_t NOF_POLS = 2;
constexpr uint16_t FIRST_CHANNEL = 64;
constexpr uint8_t NOF_CHANNELS = 3;
constexpr uint64_t COUNTER_RANGE = 1ull << 24;

class SweepTest : public ::testing::Test
{
protected:
    // One buffer per channel, so the next sweep starts in a released buffer
    DoubleBuffer buffer{NOF_STREAMS, NOF_SAMPLES, NOF_POLS, /*nbuffers=*/NOF_CHANNELS};

    // Position of the last packet, as the correlator consumers keep it
    uint64_t last_position = 0;

    // Send the packet at `position` in each stream the way the correlator
    // consumers do, with its 24-bit counter. Its samples hold `value`, so a
    // buffer shows which packets it received.
    void send_all_streams(uint64_t position, uint16_t channel, uint16_t value)
    {
        std::vector<uint16_t> payload(SAMPLES_PER_PACKET * NOF_POLS, value);
        uint32_t counter = static_cast<uint32_t>(position % COUNTER_RANGE);
        for (uint16_t tile = 0; tile < NOF_TILES; ++tile)
            for (uint8_t fpga = 0; fpga < 2; ++fpga)
            {
                last_position = packet_position(last_position, counter);
                uint32_t index = static_cast<uint32_t>(last_position % PACKETS_PER_CHANNEL);
                buffer.write_data_single_channel(tile * 2 + fpga, 1, channel, index,
                                                 SAMPLES_PER_PACKET, payload.data(),
                                                 1000.0 + (position % 1000000) * SAMPLES_PER_PACKET * 1.08e-6,
                                                 static_cast<uint8_t>(tile), /*station_id=*/1);
            }
    }

    // Send a sweep from its start. The first `lost` packets of every stream
    // never arrive. The samples of each packet hold its channel.
    void send_sweep(uint32_t lost = 0)
    {
        last_position = 0;
        for (uint64_t position = lost; position < NOF_CHANNELS * PACKETS_PER_CHANNEL; ++position)
        {
            uint16_t channel = FIRST_CHANNEL + position / PACKETS_PER_CHANNEL;
            send_all_streams(position, channel, channel);
        }
        buffer.finish_write();
    }

    // Check that the next integration has channel `channel`, has `packets`
    // packets from each stream, and that every sample holds `value`.
    void expect_integration(uint16_t channel, uint32_t packets, uint16_t value)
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
                              value)
                        << "sample " << sample << " stream " << stream;
        buffer.release_buffer();
    }

    void expect_sweep(uint32_t lost = 0)
    {
        expect_integration(FIRST_CHANNEL, PACKETS_PER_CHANNEL - lost, FIRST_CHANNEL);
        for (uint16_t k = 1; k < NOF_CHANNELS; ++k)
            expect_integration(FIRST_CHANNEL + k, PACKETS_PER_CHANNEL, FIRST_CHANNEL + k);
    }
};

} // namespace

// Every tile's FPGA 0 sends counter 0 at the start of the sweep. Each
// integration must still hold exactly one channel.
TEST_F(SweepTest, FullStationSweepFillsOneChannelPerIntegration)
{
    send_sweep();
    expect_sweep();
    EXPECT_EQ(buffer.read_buffer(), nullptr);
}

// Packets lost at the start of the sweep leave a gap in the first integration
// and move no packet into another channel's integration.
TEST_F(SweepTest, StartLossKeepsChannelsApart)
{
    send_sweep(/*lost=*/3);
    expect_sweep(/*lost=*/3);
    EXPECT_EQ(buffer.read_buffer(), nullptr);
}

// After a stream ends, the producer moves to a released buffer. The next sweep
// must fill it, and not send every packet to the buffer before it.
TEST_F(SweepTest, NextSweepFillsReleasedBuffers)
{
    send_sweep();
    expect_sweep();

    send_sweep();
    expect_sweep();
}

// A continuous capture passes the 24-bit counter wrap. 2^24 is not a multiple
// of the packets in an integration, so each integration must still be whole and
// hold no packet from another integration. The samples of each packet hold the
// number of its integration.
TEST_F(SweepTest, ContinuousCaptureCrossesCounterWrap)
{
    // The integration that holds the wrap is the second one
    const uint64_t start = (COUNTER_RANGE / PACKETS_PER_CHANNEL - 1) * PACKETS_PER_CHANNEL;
    ASSERT_LT(start + PACKETS_PER_CHANNEL, COUNTER_RANGE);
    ASSERT_GT(start + 2 * PACKETS_PER_CHANNEL, COUNTER_RANGE);

    last_position = start;
    for (uint64_t position = start; position < start + NOF_CHANNELS * PACKETS_PER_CHANNEL; ++position)
        send_all_streams(position, FIRST_CHANNEL,
                         static_cast<uint16_t>((position - start) / PACKETS_PER_CHANNEL));
    buffer.finish_write();

    for (uint16_t k = 0; k < NOF_CHANNELS; ++k)
        expect_integration(FIRST_CHANNEL, PACKETS_PER_CHANNEL, k);
}

TEST(PacketPositionTest, CountsOnAcrossTheWrap)
{
    EXPECT_EQ(packet_position(0, 10), 10u);
    EXPECT_EQ(packet_position(COUNTER_RANGE - 1, 0), COUNTER_RANGE);
    EXPECT_EQ(packet_position(COUNTER_RANGE + 1, COUNTER_RANGE - 1), COUNTER_RANGE - 1);
    EXPECT_EQ(packet_position(3 * COUNTER_RANGE - 2, 1), 3 * COUNTER_RANGE + 1);
}
