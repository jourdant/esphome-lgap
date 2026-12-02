"""
Tests for HA commands that arrive while a request is in flight.

LGAP::loop() sends a request and returns; the response is read on later loop
iterations. Home Assistant API calls (control()) are processed in between, so a
command can arrive after a READ was sent but before its response is handled.
That response must not be mistaken for the response to the new command's WRITE.
"""

from .lgap_model import MODE_OFF, MODE_COOL, MODE_HEAT


class TestCommandDuringInFlightRead:
    def test_off_during_inflight_read_is_sent(self, sim_on):
        """HA OFF arrives while a READ is in flight: the OFF must still reach the AC."""
        s = sim_on

        s.run_cycle_with_command_in_flight(mode=MODE_OFF)
        s.run_cycles(6)

        assert s.ac.power_state == 0
        assert s.esp.mode == MODE_OFF
        assert s.esp.power_state_ == 0

    def test_off_during_inflight_read_does_not_bounce_back(self, sim_on):
        """After the race, HA must not see the AC 'turn on again' from stale state."""
        s = sim_on

        s.run_cycle_with_command_in_flight(mode=MODE_OFF)
        modes = []
        for _ in range(10):
            s.run_cycle()
            modes.append(s.esp.mode)

        assert all(m == MODE_OFF for m in modes), modes

    def test_on_during_inflight_read_is_sent(self, sim):
        """Same race in the other direction: HA ON while a READ is in flight."""
        s = sim
        s.run_cycle()  # first state: AC off

        s.run_cycle_with_command_in_flight(mode=MODE_HEAT, temperature=22.0)
        s.run_cycles(6)

        assert s.ac.power_state == 1
        assert s.ac.mode == 4  # HEAT
        assert s.esp.mode == MODE_HEAT


class TestCommandDuringInFlightWrite:
    def test_new_command_during_inflight_write_is_sent(self, sim_on):
        """
        A WRITE (temperature change) is in flight when HA sends OFF.
        The OFF must be sent with the next request, not dropped when the
        earlier WRITE's response clears the pending flag.
        """
        s = sim_on

        s.ha_command(temperature=22.0)
        s.run_cycle_with_command_in_flight(mode=MODE_OFF)
        s.run_cycles(6)

        assert s.ac.power_state == 0
        assert s.esp.mode == MODE_OFF


class TestLostWriteResponse:
    def test_write_resent_when_request_lost(self, sim_on):
        """The WRITE frame never reached the AC: it must be sent again."""
        s = sim_on

        s.ha_turn_off()
        s.run_cycle_no_response(delivered=False)
        s.run_cycles(6)

        assert s.ac.power_state == 0
        assert s.esp.mode == MODE_OFF

    def test_write_resent_when_response_lost(self, sim_on):
        """The AC applied the WRITE but the response was lost: state stays consistent."""
        s = sim_on

        s.ha_turn_off()
        s.run_cycle_no_response(delivered=True)
        s.run_cycles(6)

        assert s.ac.power_state == 0
        assert s.esp.mode == MODE_OFF
