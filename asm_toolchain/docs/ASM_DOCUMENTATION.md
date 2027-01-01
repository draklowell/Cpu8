# Documentation assembler CPU8/16

## 1. Overview

CPU8/16 — це навчальний кастомний асемблер для однойменного 8-бітного процесора з вибірковою підтримкою 16-бітних операцій. Джерельні файли проходять через GCC-препроцесор (`cpp`), тому можна використовувати `#define`, `#include`, `#ifdef` та інші директиви. Процес складання виконується у два проходи: **Pass1** збирає мітки та формує таблицю символів, а **Pass2** підставляє адреси й генерує машинний код. Результатом є плоский ROM-образ на 16 КБ, заповнений байтами `0xFF`, у який потрапляють секції `.text` та `.rodata`.

## 2. Syntax basics

Кожен рядок інструкції має формат:

```
<label>:    <mnemonic> <operand1>, <operand2>   ; optional comment
```

- **Мітки** оголошуються через `label:` і можуть використовуватись як адреси.
- **Регістр** нечутливий до регістру запису: `AC`, `ac`, `Ac` — тотожні.
- **Числові літерали**:
  - десяткові: `13`
  - шістнадцяткові: `0x12FF`
  - двійкові: `0b10101010`

## 3. Sections and directives

Нижче наведені стандартні секції з прикладами використання:

### `.text` — код

```asm
.text
.global main
main:
    ldi ac, 0x01
    hlt
```

### `.rodata` — константи

```asm
.rodata
msg: .asciz "Hi"
```

### `.data` — ініціалізовані змінні

`cpua --object` preserves initialized `.data` in the object file. Both `cpua` flat ROM output and `cpul` reject initialized `.data`. Use `.rodata` for ROM tables. To initialize RAM, reserve storage in `.bss` and copy the values in startup code.

```asm
.rodata
init_value: .word 0x1234
```

### `.bss` — неініціалізовані змінні

У секції `.bss` дані **не** емітяться — асемблер лише підраховує розмір.

```asm
.bss
array:
    .res 64    ; резервує 64 байти, не емітиться у бінарник
```

### `.globl` / `.extern`

```asm
.globl main
.extern memcpy
```

### Directives for data definition

- `.byte`, `.word`, `.ascii`, `.asciz` — формують байти у поточній секції (**заборонено** у `.bss`).
- `.res` — резервує байти лише у `.bss`.

## 4. Adddresation and operand types

| Тип                 | Приклад          | Опис                            |
| ------------------- | ---------------- | ------------------------------- |
| Імедіатна           | `ldi ac, 0x12`   | Завантажує константу у регістр. |
| Абсолютна пам’ять   | `ld ac, [label]` | Читає байт із адреси в пам’яті. |
| Регістр до регістра | `mov xh, ac`     | Копіює значення між регістрами. |
| 16-бітні адреси     | `ldi z, label`   | Завантажує повну адресу мітки.  |

`ldi` takes a byte for `ac`, `xh`, `yl`, `yh`, `fr`, `zl` and `zh`. It always takes a big-endian word for `x`, `y`, `z` and `sp`, even for values below 256. Use `ldi z, label` for an address or `ld zl, [label]` for a byte at that address. Use `cpua --object` and `cpul` for sources that reference labels.

## 5. Mnemonics and instruction set

Інструкції групуються за функціями, подібно до документації AVR:

- **LDI / LD / ST** — завантаження та збереження даних (безпосередні, абсолютні, через покажчики).
- **MOV / PUSH / POP** — передавання даних між регістрами та стеком.
- **CALL / RET / JMP / JZ / JC / ...** — передавання керування.
- **ADD / SUB / NAND / NOR / XOR / NOT / INC / DEC / ...** — арифметико-логічні операції.

Кожна канонічна форма зберігається у таблиці `table.csv`. Людські записи на кшталт `mov ac, xh` автоматично нормалізуються до канонічних імен із дефісами (`mov-ac-xh`) під час підбору опкодів.

## 6. Examples

### Приклад із константою в `.rodata`

```asm
.rodata
msg: .asciz "Hi"

.text
.global main
main:
    ldi z, msg
    ld ac, [msg]
    intd
    shl
    inte
    hlt
```

### Example with `.bss`

```asm
.bss
n: .res 4

.text
main:
    ldi sp, 0xFFFF
    st [n], ac
    hlt
```

## 7. Diagnostics — error messages

| Помилка                            | Пояснення                                        |
| ---------------------------------- | ------------------------------------------------ |
| `undefined symbol`                 | Посилання на мітку, яка не визначена.            |
| `invalid operands for instruction` | Невідповідні операнди, наприклад `mov ac, 0x12`. |
| `does not fit into 8-bit register` | `ldi ac, 0x1234` exceeds the destination width.  |
| `.byte not allowed in .bss`        | Заборонені директиви в секції `.bss`.            |
| `unknown instruction`              | Мнемоніка відсутня у `table.csv`.                |

______________________________________________________________________

## CLI utilities

### `cpua`

```bash
Usage: cpua [options] <input.asm> [output]
Options:
  -o <file>         Output path (bin or obj)
  --object          Emit relocatable object (.o)
  --no-preprocess   Do not run external preprocessor
  --verbose         Print section size summary
  --help            Show this help message
```

- **Базова збірка ROM** (16 КБ образ, заповнений `0xFF`):

  ```bash
  build/asm_toolchain/bin/cpua program.S build/program.bin
  ```

- **Вивід обʼєкта для лінкера**:

  ```bash
  build/asm_toolchain/bin/cpua --object -o build/program.o program.S
  ```

  У цьому режимі `.text`, `.rodata` та релокації зберігаються для подальшого лінкування.

- **Вимкнення зовнішнього препроцесора** — корисно, якщо файл уже пройшов `cpp` або препроцесор не потрібен (притримуємось конвенції, що .s файли не потребують препроцесингу, а .S файли — потребують):

  ```bash
  build/asm_toolchain/bin/cpua --no-preprocess program_pp.S build/program.bin
  ```

- **Додаткові підказки про розмір секцій**:

  ```bash
  build/asm_toolchain/bin/cpua --verbose program.S build/program.bin
  ```

  Після успішної збірки утиліта виведе кількість байтів у `.text` та `.rodata`, а також сумарний розмір ROM.

### `cpul`

```bash
Usage: cpul <out.bin> <in1.o> [in2.o ...] [--map <file.map>] [--entry <sym>] [--rom-size N] [--rom-fill 0xFF]
```

Run `make asm` from the project root to build both tools. The CPU starts at `0x0000`. The linker concatenates code in input order. `--entry` checks that the named global symbol lies in ROM and defaults to `main`. It leaves the code order unchanged. Place startup code or an explicit jump at address zero and check the map. The default ROM is 16 KiB with `0xFF` fill.

```bash
bin=build/asm_toolchain/bin
"$bin/cpua" --no-preprocess --object asm_toolchain/examples_asm/main.s build/main.o
"$bin/cpua" --no-preprocess --object asm_toolchain/examples_asm/sum.s build/sum.o
"$bin/cpul" build/program.bin build/main.o build/sum.o --entry main --map build/program.map
```

This order places `main` at `0x0000`. Putting `sum.o` first places `sum` at reset and `main` at `0x0002`. Use `cpul --help` to review the entry check.

- **Генерація map-файлу з розкладкою символів**:

  ```bash
  build/asm_toolchain/bin/cpul build/program.bin build/main.o build/sum.o --map build/program.map
  ```

- **Контроль розміру та заповнення ROM** (байтове значення можна задавати у будь-якій нотації, що підтримується `std::stoul`):

  ```bash
  build/asm_toolchain/bin/cpul build/program.bin build/main.o build/sum.o --rom-size 8192 --rom-fill 0x00
  ```
