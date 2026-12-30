from simulator.engine.entities.base import Component


class IC74181(Component):
    VCC = "24"
    GND = "12"

    A = ["2", "23", "21", "19"]
    B = ["1", "22", "20", "18"]
    S = ["6", "5", "4", "3"]
    F = ["9", "10", "11", "13"]
    M = "8"  # Mode: H=Logic, L=Arithmetic
    N_CN = "7"  # Carry In (Active LOW)

    AEQB = "14"  # A=B not used
    P = "15"  # Carry Propagate not used
    G = "17"  # Carry Generate not used
    N_CN4 = "16"  # Carry Out (Active LOW)

    def _get(self, pin_list: list[str]) -> int:
        val = 0
        for i, pin in enumerate(pin_list):
            if self.get(pin):
                val |= 1 << i

        return val

    def _get_input_a(self):
        return self._get(self.A)

    def _get_input_b(self):
        return self._get(self.B)

    def _get_select(self):
        return self._get(self.S)

    def _set_output(self, value: int):
        for i, pin in enumerate(self.F):
            self.set(pin, bool(value & (1 << i)))

    def propagate(self):
        if not self.get(self.VCC) or self.get(self.GND):
            return

        a = self._get_input_a()
        b = self._get_input_b()
        s = self._get_select()
        m = self.get(self.M)

        carry_in = not self.get(self.N_CN)
        s0, s1, s2, s3 = (0xF if s >> i & 1 else 0 for i in range(4))

        propagate = a | (b & s0) | (~b & s1 & 0xF)
        generate = (a & ~b & s2) | (a & b & s3)
        total = propagate + generate + carry_in

        result = ~(propagate ^ generate) & 0xF if m else total & 0xF

        self._set_output(result)
        self.set(self.N_CN4, total <= 0xF)
