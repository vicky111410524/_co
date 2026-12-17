import sys
import os
import re

# ==========================================
# 1. 詞法分析器 (JackTokenizer)
# ==========================================
class JackTokenizer:
    KEYWORDS = {
        'class', 'constructor', 'function', 'method', 'field', 'static',
        'var', 'int', 'char', 'boolean', 'void', 'true', 'false', 'null',
        'this', 'let', 'do', 'if', 'else', 'while', 'return'
    }
    SYMBOLS = {
        '{', '}', '(', ')', '[', ']', '.', ',', ';', '+', '-', '*', '/',
        '&', '|', '<', '>', '=', '~'
    }

    def __init__(self, input_file):
        with open(input_file, 'r', encoding='utf-8') as f:
            content = f.read()
        
        # 移除多行註解 /* ... */ 與單行註解 // ...
        content = re.sub(r'/\*.*?\*/', ' ', content, flags=re.DOTALL)
        content = re.sub(r'//.*', ' ', content)

        # 使用正則表達式切分 Token：字串常數 | 符號 | 單字/數字
        token_pattern = r'"[^"\n]*"|[{}()\[\].,;+\-*/&|<>=~]|[a-zA-Z_][a-zA-Z0-9_]*|[0-9]+'
        raw_tokens = re.findall(token_pattern, content)

        self.tokens = []
        for tok in raw_tokens:
            if tok in self.KEYWORDS:
                self.tokens.append(('KEYWORD', tok))
            elif tok in self.SYMBOLS:
                self.tokens.append(('SYMBOL', tok))
            elif tok.isdigit():
                self.tokens.append(('INT_CONST', int(tok)))
            elif tok.startswith('"') and tok.endswith('"'):
                self.tokens.append(('STRING_CONST', tok[1:-1]))
            else:
                self.tokens.append(('IDENTIFIER', tok))

        self.pos = -1
        self.current_token = None

    def has_more_tokens(self):
        return self.pos + 1 < len(self.tokens)

    def advance(self):
        if self.has_more_tokens():
            self.pos += 1
            self.current_token = self.tokens[self.pos]

    def peek(self):
        if self.has_more_tokens():
            return self.tokens[self.pos + 1]
        return (None, None)

    def token_type(self):
        return self.current_token[0]

    def key_word(self):
        return self.current_token[1]

    def symbol(self):
        return self.current_token[1]

    def identifier(self):
        return self.current_token[1]

    def int_val(self):
        return self.current_token[1]

    def string_val(self):
        return self.current_token[1]


# ==========================================
# 2. 符號表 (SymbolTable)
# ==========================================
class SymbolTable:
    def __init__(self):
        self.class_scope = {}
        self.subroutine_scope = {}
        self.counts = {'STATIC': 0, 'FIELD': 0, 'ARG': 0, 'VAR': 0}

    def start_subroutine(self):
        self.subroutine_scope.clear()
        self.counts['ARG'] = 0
        self.counts['VAR'] = 0

    def define(self, name, var_type, kind):
        index = self.counts[kind]
        self.counts[kind] += 1
        if kind in ('STATIC', 'FIELD'):
            self.class_scope[name] = (var_type, kind, index)
        else:
            self.subroutine_scope[name] = (var_type, kind, index)

    def var_count(self, kind):
        return self.counts[kind]

    def kind_of(self, name):
        if name in self.subroutine_scope:
            return self.subroutine_scope[name][1]
        if name in self.class_scope:
            return self.class_scope[name][1]
        return None

    def type_of(self, name):
        if name in self.subroutine_scope:
            return self.subroutine_scope[name][0]
        if name in self.class_scope:
            return self.class_scope[name][0]
        return None

    def index_of(self, name):
        if name in self.subroutine_scope:
            return self.subroutine_scope[name][2]
        if name in self.class_scope:
            return self.class_scope[name][2]
        return None


# ==========================================
# 3. VM 程式碼生成器 (VMWriter)
# ==========================================
class VMWriter:
    KIND_TO_SEG = {
        'STATIC': 'static',
        'FIELD': 'this',
        'ARG': 'argument',
        'VAR': 'local'
    }

    def __init__(self, output_file):
        self.f = open(output_file, 'w', encoding='utf-8')

    def write_push(self, segment, index):
        self.f.write(f"push {segment} {index}\n")

    def write_pop(self, segment, index):
        self.f.write(f"pop {segment} {index}\n")

    def write_arithmetic(self, command):
        self.f.write(f"{command}\n")

    def write_label(self, label):
        self.f.write(f"label {label}\n")

    def write_goto(self, label):
        self.f.write(f"goto {label}\n")

    def write_if(self, label):
        self.f.write(f"if-goto {label}\n")

    def write_call(self, name, n_args):
        self.f.write(f"call {name} {n_args}\n")

    def write_function(self, name, n_locals):
        self.f.write(f"function {name} {n_locals}\n")

    def write_return(self):
        self.f.write("return\n")

    def close(self):
        self.f.close()


# ==========================================
# 4. 語法與語意編譯引擎 (CompilationEngine)
# ==========================================
class CompilationEngine:
    OP_MAP = {
        '+': 'add',
        '-': 'sub',
        '&': 'and',
        '|': 'or',
        '<': 'lt',
        '>': 'gt',
        '=': 'eq'
    }

    def __init__(self, tokenizer, vm_writer):
        self.tok = tokenizer
        self.vm = vm_writer
        self.symbols = SymbolTable()
        self.class_name = ""
        self.label_counter = 0

    def _next_label(self, prefix):
        lbl = f"{prefix}_{self.label_counter}"
        self.label_counter += 1
        return lbl

    def _eat(self, expected=None):
        val = self.tok.current_token[1]
        if expected is not None and val != expected:
            raise SyntaxError(f"Expected '{expected}', got '{val}'")
        self.tok.advance()
        return val

    def compile_class(self):
        self.tok.advance()
        self._eat('class')
        self.class_name = self._eat()
        self._eat('{')

        while self.tok.current_token and self.tok.key_word() in ('static', 'field'):
            self.compile_class_var_dec()

        while self.tok.current_token and self.tok.key_word() in ('constructor', 'function', 'method'):
            self.compile_subroutine()

        self._eat('}')
        self.vm.close()

    def compile_class_var_dec(self):
        kind = self._eat().upper()  # STATIC or FIELD
        var_type = self._eat()
        name = self._eat()
        self.symbols.define(name, var_type, kind)

        while self.tok.symbol() == ',':
            self._eat(',')
            name = self._eat()
            self.symbols.define(name, var_type, kind)

        self._eat(';')

    def compile_subroutine(self):
        self.symbols.start_subroutine()
        sub_type = self._eat()  # constructor, function, method
        self._eat()             # return type (void or type)
        sub_name = self._eat()

        if sub_type == 'method':
            self.symbols.define('this', self.class_name, 'ARG')

        self._eat('(')
        self.compile_parameter_list()
        self._eat(')')

        # subroutineBody
        self._eat('{')
        while self.tok.key_word() == 'var':
            self.compile_var_dec()

        n_locals = self.symbols.var_count('VAR')
        self.vm.write_function(f"{self.class_name}.{sub_name}", n_locals)

        if sub_type == 'constructor':
            n_fields = self.symbols.var_count('FIELD')
            self.vm.write_push('constant', n_fields)
            self.vm.write_call('Memory.alloc', 1)
            self.vm.write_pop('pointer', 0)
        elif sub_type == 'method':
            self.vm.write_push('argument', 0)
            self.vm.write_pop('pointer', 0)

        self.compile_statements()
        self._eat('}')

    def compile_parameter_list(self):
        if self.tok.symbol() != ')':
            var_type = self._eat()
            name = self._eat()
            self.symbols.define(name, var_type, 'ARG')

            while self.tok.symbol() == ',':
                self._eat(',')
                var_type = self._eat()
                name = self._eat()
                self.symbols.define(name, var_type, 'ARG')

    def compile_var_dec(self):
        self._eat('var')
        var_type = self._eat()
        name = self._eat()
        self.symbols.define(name, var_type, 'VAR')

        while self.tok.symbol() == ',':
            self._eat(',')
            name = self._eat()
            self.symbols.define(name, var_type, 'VAR')

        self._eat(';')

    def compile_statements(self):
        while self.tok.token_type() == 'KEYWORD' and self.tok.key_word() in ('let', 'if', 'while', 'do', 'return'):
            kw = self.tok.key_word()
            if kw == 'let':
                self.compile_let()
            elif kw == 'if':
                self.compile_if()
            elif kw == 'while':
                self.compile_while()
            elif kw == 'do':
                self.compile_do()
            elif kw == 'return':
                self.compile_return()

    def compile_let(self):
        self._eat('let')
        var_name = self._eat()
        kind = self.symbols.kind_of(var_name)
        seg = VMWriter.KIND_TO_SEG[kind]
        idx = self.symbols.index_of(var_name)

        is_array = False
        if self.tok.symbol() == '[':
            is_array = True
            self._eat('[')
            self.compile_expression()
            self._eat(']')
            self.vm.write_push(seg, idx)
            self.vm.write_arithmetic('add')

        self._eat('=')
        self.compile_expression()
        self._eat(';')

        if is_array:
            self.vm.write_pop('temp', 0)
            self.vm.write_pop('pointer', 1)
            self.vm.write_push('temp', 0)
            self.vm.write_pop('that', 0)
        else:
            self.vm.write_pop(seg, idx)

    def compile_if(self):
        lbl_else = self._next_label("IF_FALSE")
        lbl_end = self._next_label("IF_END")

        self._eat('if')
        self._eat('(')
        self.compile_expression()
        self._eat(')')

        self.vm.write_arithmetic('not')
        self.vm.write_if(lbl_else)

        self._eat('{')
        self.compile_statements()
        self._eat('}')

        if self.tok.token_type() == 'KEYWORD' and self.tok.key_word() == 'else':
            self.vm.write_goto(lbl_end)
            self.vm.write_label(lbl_else)
            self._eat('else')
            self._eat('{')
            self.compile_statements()
            self._eat('}')
            self.vm.write_label(lbl_end)
        else:
            self.vm.write_label(lbl_else)

    def compile_while(self):
        lbl_start = self._next_label("WHILE_EXP")
        lbl_end = self._next_label("WHILE_END")

        self.vm.write_label(lbl_start)
        self._eat('while')
        self._eat('(')
        self.compile_expression()
        self._eat(')')

        self.vm.write_arithmetic('not')
        self.vm.write_if(lbl_end)

        self._eat('{')
        self.compile_statements()
        self._eat('}')

        self.vm.write_goto(lbl_start)
        self.vm.write_label(lbl_end)

    def compile_do(self):
        self._eat('do')
        self._compile_subroutine_call()
        self._eat(';')
        self.vm.write_pop('temp', 0)  # 丟棄 void 回傳值

    def compile_return(self):
        self._eat('return')
        if self.tok.symbol() != ';':
            self.compile_expression()
        else:
            self.vm.write_push('constant', 0)
        self._eat(';')
        self.vm.write_return()

    def compile_expression(self):
        self.compile_term()
        while self.tok.token_type() == 'SYMBOL' and self.tok.symbol() in ('+', '-', '*', '/', '&', '|', '<', '>', '='):
            op = self._eat()
            self.compile_term()
            if op == '*':
                self.vm.write_call('Math.multiply', 2)
            elif op == '/':
                self.vm.write_call('Math.divide', 2)
            else:
                self.vm.write_arithmetic(self.OP_MAP[op])

    def compile_term(self):
        ttype = self.tok.token_type()

        if ttype == 'INT_CONST':
            val = self._eat()
            self.vm.write_push('constant', val)

        elif ttype == 'STRING_CONST':
            s = self._eat()
            self.vm.write_push('constant', len(s))
            self.vm.write_call('String.new', 1)
            for ch in s:
                self.vm.write_push('constant', ord(ch))
                self.vm.write_call('String.appendChar', 2)

        elif ttype == 'KEYWORD':
            kw = self._eat()
            if kw == 'true':
                self.vm.write_push('constant', 0)
                self.vm.write_arithmetic('not')
            elif kw in ('false', 'null'):
                self.vm.write_push('constant', 0)
            elif kw == 'this':
                self.vm.write_push('pointer', 0)

        elif ttype == 'SYMBOL':
            sym = self.tok.symbol()
            if sym == '(':
                self._eat('(')
                self.compile_expression()
                self._eat(')')
            elif sym in ('-', '~'):
                op = self._eat()
                self.compile_term()
                self.vm.write_arithmetic('neg' if op == '-' else 'not')

        elif ttype == 'IDENTIFIER':
            next_tok = self.tok.peek()
            if next_tok[1] == '[':
                var_name = self._eat()
                kind = self.symbols.kind_of(var_name)
                self.vm.write_push(VMWriter.KIND_TO_SEG[kind], self.symbols.index_of(var_name))
                self._eat('[')
                self.compile_expression()
                self._eat(']')
                self.vm.write_arithmetic('add')
                self.vm.write_pop('pointer', 1)
                self.vm.write_push('that', 0)
            elif next_tok[1] in ('(', '.'):
                self._compile_subroutine_call()
            else:
                var_name = self._eat()
                kind = self.symbols.kind_of(var_name)
                self.vm.write_push(VMWriter.KIND_TO_SEG[kind], self.symbols.index_of(var_name))

    def _compile_subroutine_call(self):
        first_name = self._eat()
        n_args = 0

        if self.tok.symbol() == '.':
            self._eat('.')
            sub_name = self._eat()
            kind = self.symbols.kind_of(first_name)
            if kind is not None:
                # 呼叫物件方法 (obj.method())
                obj_type = self.symbols.type_of(first_name)
                self.vm.write_push(VMWriter.KIND_TO_SEG[kind], self.symbols.index_of(first_name))
                full_name = f"{obj_type}.{sub_name}"
                n_args = 1
            else:
                # 呼叫靜態函式或建構子 (Class.func())
                full_name = f"{first_name}.{sub_name}"
        else:
            # 呼叫同類別內的方法 (method())
            self.vm.write_push('pointer', 0)
            full_name = f"{self.class_name}.{first_name}"
            n_args = 1

        self._eat('(')
        n_args += self.compile_expression_list()
        self._eat(')')
        self.vm.write_call(full_name, n_args)

    def compile_expression_list(self):
        count = 0
        if self.tok.symbol() != ')':
            self.compile_expression()
            count += 1
            while self.tok.symbol() == ',':
                self._eat(',')
                self.compile_expression()
                count += 1
        return count


# ==========================================
# 5. 主程式進入點 (JackCompiler)
# ==========================================
def compile_file(jack_path):
    vm_path = os.path.splitext(jack_path)[0] + '.vm'
    print(f"Compiling: {jack_path} -> {vm_path}")
    tokenizer = JackTokenizer(jack_path)
    vm_writer = VMWriter(vm_path)
    engine = CompilationEngine(tokenizer, vm_writer)
    engine.compile_class()

def main():
    if len(sys.argv) != 2:
        print("Usage: python JackCompiler.py <file.jack | directory>")
        sys.exit(1)

    target = sys.argv[1]
    if os.path.isdir(target):
        for fname in os.listdir(target):
            if fname.endswith('.jack'):
                compile_file(os.path.join(target, fname))
    elif os.path.isfile(target) and target.endswith('.jack'):
        compile_file(target)
    else:
        print("Error: Please provide a valid .jack file or directory.")

if __name__ == '__main__':
    main()
