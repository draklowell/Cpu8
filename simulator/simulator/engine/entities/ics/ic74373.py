from simulator.engine.entities.base import Component


class IC74373(Component):
    """Octal transparent D-type latch with 3-state outputs.

    Pin numbers follow the DIP-20 package and the 'LS373 function table in the Texas Instruments
    datasheet SDLS165B (https://www.ti.com/lit/gpn/sn74ls373). The outputs follow the data inputs
    while LE is high, hold the latched data while LE is low, and are released while N_OE is high.

    Attributes:
        VCC: Supply pin.
        GND: Ground pin.
        N_OE: Active-low output control, named OC in the datasheet. It does not affect the latches.
        LE: Active-high latch enable, named C in the datasheet.
        D: Data input pins ordered from D0 to D7, named 1D to 8D in the datasheet.
        Q: Output pins ordered from Q0 to Q7, named 1Q to 8Q in the datasheet.
        internal_state: Latched byte with D0 in the least significant bit.
    """

    VCC = "20"
    GND = "10"

    N_OE = "1"
    LE = "11"

    D = ["3", "4", "7", "8", "13", "14", "17", "18"]
    Q = ["2", "5", "6", "9", "12", "15", "16", "19"]

    internal_state: int

    def _init(self) -> None:
        self.internal_state = 0

    def get_variable_sizes(self) -> dict[str, int]:
        """Return the widths of the inspectable variables.

        Returns:
            Variable names mapped to widths in bits.
        """
        return {"Q": 8}

    def get_variables(self) -> dict[str, int]:
        """Return the latched data.

        Returns:
            Variable names mapped to their current values.
        """
        return {"Q": self.internal_state}

    def set_variable(self, var: str, value: int) -> bool:
        """Overwrite the latched data.

        Args:
            var: Variable name, where only Q is supported.
            value: New value, truncated to 8 bits.

        Returns:
            Whether the variable exists.
        """
        if var != "Q":
            return False

        self.internal_state = value & 0xFF
        self.log(f"Setting Q to {self.internal_state} ({self.internal_state:02X})")
        return True

    def propagate(self) -> None:
        """Update the latches from the inputs and drive the enabled outputs."""
        if not self.get(self.VCC) or self.get(self.GND):
            return

        if self.get(self.LE):
            self.internal_state = sum(self.get(pin) << i for i, pin in enumerate(self.D))

        if self.get(self.N_OE):
            return

        for i, pin in enumerate(self.Q):
            self.set(pin, bool(self.internal_state >> i & 1))
