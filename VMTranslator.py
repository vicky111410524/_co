import sys
from pathlib import Path


class Parser:
    """負責讀取 .vm 檔案、清除註解與空白，並拆解每行指令與參數。"""

    ARITHMETIC_COMMANDS = {"add", "sub", "neg", "eq", "gt", "lt", "and", "or", "not"}

    def __init__(self, vm_file: Path):
        raw_lines = vm_file.read_text(encoding="utf-8").splitlines()
        self.commands = []
        for line in raw_lines:
            clean = line.split("//")[0].strip()
            if clean:
                self.commands.append(clean)
        self.index = -1
        self.current_command = ""

    def has_more_lines(self) -> bool:
        return self.index + 1 < len(self.commands)

    def advance(self) -> None:
        self.index += 1
        self.current_command = self.commands[self.index]

    def command_type(self) -> str:
        op = self.current_command.split()[0]
        if op in self.ARITHMETIC_COMMANDS:
            return "C_ARITHMETIC"
        return {
            "push": "C_PUSH",
            "pop": "C_POP",
            "label": "C_LABEL",
            "goto": "C_GOTO",
            "if-goto": "C_IF",
            "function": "C_FUNCTION",
            "return": "C_RETURN",
            "call": "C_CALL",
        }[op]

    def arg1(self) -> str:
        parts = self.current_command.split()
        if self.command_type() == "C_ARITHMETIC":
            return parts[0]
        return parts[1]

    def arg2(self) -> int:
        return int(self.current_command.split()[2])


class CodeWriter:
    """負責將 VM 指令翻譯成對應的 Hack 組合語言（.asm）。"""

    SEGMENT_MAP = {
        "local": "LCL",
        "argument": "ARG",
        "this": "THIS",
        "that": "THAT",
    }

    def __init__(self, output_file: Path):
        self.output_file = output_file
        self.lines = []
        self.file_name = ""
        self.current_function = ""
        self.label_counter = 0
        self.call_counter = 0

    def set_file_name(self, file_name: str) -> None:
        self.file_name = file_name

    def _emit(self, *asm_lines: str) -> None:
        self.lines.extend(asm_lines)

    def _push_d(self) -> None:
        self._emit("@SP", "A=M", "M=D", "@SP", "M=M+1")

    def _pop_to_d(self) -> None:
        self._emit("@SP", "AM=M-1", "D=M")

    def _format_label(self, label: str) -> str:
        if self.current_function:
            return f"{self.current_function}${label}"
        return label

    def write_init(self) -> None:
        """產生啟動碼：設定 SP=256 並呼叫 Sys.init。"""
        self._emit("// Bootstrap code", "@256", "D=A", "@SP", "M=D")
        self.write_call("Sys.init", 0)

    def write_arithmetic(self, command: str) -> None:
        self._emit(f"// {command}")
        if command in ("add", "sub", "and", "or"):
            op = {"add": "D+M", "sub": "M-D", "and": "D&M", "or": "D|M"}[command]
            self._emit("@SP", "AM=M-1", "D=M", "A=A-1", f"M={op}")
        elif command in ("neg", "not"):
            op = {"neg": "-M", "not": "!M"}[command]
            self._emit("@SP", "A=M-1", f"M={op}")
        elif command in ("eq", "gt", "lt"):
            jmp = {"eq": "JEQ", "gt": "JGT", "lt": "JLT"}[command]
            idx = self.label_counter
            self.label_counter += 1
            true_lbl = f"CMP_TRUE_{idx}"
            end_lbl = f"CMP_END_{idx}"
            self._emit(
                "@SP",
                "AM=M-1",
                "D=M",
                "A=A-1",
                "D=M-D",
                f"@{true_lbl}",
                f"D;{jmp}",
                "@SP",
                "A=M-1",
                "M=0",
                f"@{end_lbl}",
                "0;JMP",
                f"({true_lbl})",
                "@SP",
                "A=M-1",
                "M=-1",
                f"({end_lbl})",
            )

    def write_push_pop(self, command: str, segment: str, index: int) -> None:
        if command == "C_PUSH":
            self._emit(f"// push {segment} {index}")
            if segment == "constant":
                self._emit(f"@{index}", "D=A")
                self._push_d()
            elif segment in self.SEGMENT_MAP:
                base = self.SEGMENT_MAP[segment]
                self._emit(f"@{index}", "D=A", f"@{base}", "A=D+M", "D=M")
                self._push_d()
            elif segment == "temp":
                self._emit(f"@{5 + index}", "D=M")
                self._push_d()
            elif segment == "pointer":
                ptr = "THIS" if index == 0 else "THAT"
                self._emit(f"@{ptr}", "D=M")
                self._push_d()
            elif segment == "static":
                self._emit(f"@{self.file_name}.{index}", "D=M")
                self._push_d()

        elif command == "C_POP":
            self._emit(f"// pop {segment} {index}")
            if segment in self.SEGMENT_MAP:
                base = self.SEGMENT_MAP[segment]
                self._emit(f"@{index}", "D=A", f"@{base}", "D=D+M", "@R13", "M=D")
                self._pop_to_d()
                self._emit("@R13", "A=M", "M=D")
            elif segment == "temp":
                self._pop_to_d()
                self._emit(f"@{5 + index}", "M=D")
            elif segment == "pointer":
                ptr = "THIS" if index == 0 else "THAT"
                self._pop_to_d()
                self._emit(f"@{ptr}", "M=D")
            elif segment == "static":
                self._pop_to_d()
                self._emit(f"@{self.file_name}.{index}", "M=D")

    def write_label(self, label: str) -> None:
        self._emit(f"// label {label}", f"({self._format_label(label)})")

    def write_goto(self, label: str) -> None:
        self._emit(f"// goto {label}", f"@{self._format_label(label)}", "0;JMP")

    def write_if(self, label: str) -> None:
        self._emit(f"// if-goto {label}")
        self._pop_to_d()
        self._emit(f"@{self._format_label(label)}", "D;JNE")

    def write_function(self, function_name: str, n_vars: int) -> None:
        self.current_function = function_name
        self._emit(f"// function {function_name} {n_vars}", f"({function_name})")
        for _ in range(n_vars):
            self._emit("@SP", "A=M", "M=0", "@SP", "M=M+1")

    def write_call(self, function_name: str, n_args: int) -> None:
        ret_label = f"{function_name}$ret.{self.call_counter}"
        self.call_counter += 1
        self._emit(f"// call {function_name} {n_args}")
        # 保存返回位址與呼叫端狀態
        self._emit(f"@{ret_label}", "D=A")
        self._push_d()
        for reg in ("LCL", "ARG", "THIS", "THAT"):
            self._emit(f"@{reg}", "D=M")
            self._push_d()
        # ARG = SP - 5 - nArgs, LCL = SP
        self._emit("@SP", "D=M", "@5", "D=D-A", f"@{n_args}", "D=D-A", "@ARG", "M=D")
        self._emit("@SP", "D=M", "@LCL", "M=D")
        # 跳轉至目標函數
        self._emit(f"@{function_name}", "0;JMP")
        self._emit(f"({ret_label})")

    def write_return(self) -> None:
        self._emit("// return")
        # R13 = endFrame = LCL
        self._emit("@LCL", "D=M", "@R13", "M=D")
        # R14 = retAddr = *(endFrame - 5)
        self._emit("@5", "A=D-A", "D=M", "@R14", "M=D")
        # *ARG = pop()，把回傳值放到呼叫端的 ARG[0]
        self._pop_to_d()
        self._emit("@ARG", "A=M", "M=D")
        # SP = ARG + 1
        self._emit("@ARG", "D=M+1", "@SP", "M=D")
        # 依序還原 THAT, THIS, ARG, LCL
        for reg in ("THAT", "THIS", "ARG", "LCL"):
            self._emit("@R13", "AM=M-1", "D=M", f"@{reg}", "M=D")
        # 跳回 retAddr
        self._emit("@R14", "A=M", "0;JMP")

    def save(self) -> None:
        self.output_file.write_text("\n".join(self.lines) + "\n", encoding="utf-8")


def translate(input_path_str: str) -> Path:
    input_path = Path(input_path_str).resolve()
    if input_path.is_file():
        vm_files = [input_path]
        out_file = input_path.with_suffix(".asm")
    elif input_path.is_dir():
        vm_files = sorted(input_path.glob("*.vm"))
        if not vm_files:
            raise FileNotFoundError(f"在 {input_path} 中找不到任何 .vm 檔案")
        out_file = input_path / f"{input_path.name}.asm"
    else:
        raise FileNotFoundError(f"找不到路徑：{input_path}")

    writer = CodeWriter(out_file)
    # 只要目標包含 Sys.vm（例如 NestedCall、FibonacciElement、StaticsTest），就自動產生啟動碼
    if any(f.name == "Sys.vm" for f in vm_files):
        writer.write_init()

    for vm_file in vm_files:
        parser = Parser(vm_file)
        writer.set_file_name(vm_file.stem)
        while parser.has_more_lines():
            parser.advance()
            ctype = parser.command_type()
            if ctype == "C_ARITHMETIC":
                writer.write_arithmetic(parser.arg1())
            elif ctype in ("C_PUSH", "C_POP"):
                writer.write_push_pop(ctype, parser.arg1(), parser.arg2())
            elif ctype == "C_LABEL":
                writer.write_label(parser.arg1())
            elif ctype == "C_GOTO":
                writer.write_goto(parser.arg1())
            elif ctype == "C_IF":
                writer.write_if(parser.arg1())
            elif ctype == "C_FUNCTION":
                writer.write_function(parser.arg1(), parser.arg2())
            elif ctype == "C_CALL":
                writer.write_call(parser.arg1(), parser.arg2())
            elif ctype == "C_RETURN":
                writer.write_return()

    writer.save()
    return out_file


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("用法: python VMTranslator.py <檔案路徑.vm 或 資料夾路徑>")
        sys.exit(1)
    generated = translate(sys.argv[1])
    print(f"成功產生: {generated}")