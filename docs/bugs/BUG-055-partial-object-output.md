# BUG-055: Failed serialization replaces a valid object with a partial file

| Field          | Value                                                                               |
| -------------- | ----------------------------------------------------------------------------------- |
| Status         | Fixed                                                                               |
| Severity       | Medium                                                                              |
| Modules        | Object writer                                                                       |
| Parts and nets | [Serializer.cpp](../../asm_toolchain/src/Serializer.cpp), `Serializer::writeToFile` |
| Reported       | 2027-01-02, `8cb83e1`                                                               |
| Related        | [BUG-054](BUG-054-overlapping-file-paths.md)                                        |

## Affected components

| Component     | State        | Affected from                     | Affected until         |
| ------------- | ------------ | --------------------------------- | ---------------------- |
| Logisim       | Not affected |                                   |                        |
| Schematics    | Not affected |                                   |                        |
| PCB           | Not affected |                                   |                        |
| Microcode     | Not affected |                                   |                        |
| Object writer | Fixed        | Present at `adfa052` (2026-12-30) | `cb92789` (2027-01-02) |

The fault occurs in the host toolchain before execution. The CPU models, boards and microcode do not perform this operation.

## Description

The writer opens the destination before validating object counts and validates symbol names after writing sections. A late validation failure leaves an incomplete object at the requested path.

## Impact

The previous valid build artifact is lost even though assembly returns an error. A subsequent command can read the partial file.

## Fix

### Object writer

The serializer validates field widths before writing, then writes a sibling temporary file and replaces the destination after a successful close.

### Logisim, schematics and PCB

No changes required.

### Physical board rework

Not recorded.

## Workaround for earlier versions

Write to a separate path and publish the object only when assembly succeeds.

## Verification

Tests verify that a late format error neither creates a new object nor replaces a valid object.

### Before the fix

With disposable files, first assemble an object exporting `main` with a single `hlt`. The object was 66 bytes. Assemble a second source with a label of 65,536 letters followed by a colon and `hlt` on the next line, targeting the same object. `cpua --no-preprocess --object` reported `Symbol name too long to serialize`. The old object became 53 bytes, and `cpu_objdump` reported `Unexpected end of file while reading u16`.

Reproduced at `8cb83e1` and `adfa052`. The introducing commit was not traced.
