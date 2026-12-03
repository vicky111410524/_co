# Nand2Tetris Operating System (Jack OS) 深度設計與運作原理全解

本專案為 **Nand2Tetris (《計算機系統要素》/ *The Elements of Computing Systems*)** 第 12 章的微型作業系統（Jack Operating System）完整實作。

在 Nand2Tetris 的「從零建構現代電腦」架構中，我們從最底層的 NAND 邏輯閘出發，依序建構了組合邏輯與循序邏輯晶片、Hack ALU、CPU、RAM、組譯器（Assembler）、堆疊式虛擬機（VM Translator）以及高階物件導向語言 **Jack** 的編譯器（Compiler）。然而，Hack 硬體平台為了教學與架構純粹性，設計得極為精簡：
* **ALU 限制**：僅支援整數加法、減法與基本的位元邏輯運算（AND, OR, NOT），**缺乏硬體乘法器、除法器與浮點運算單元（FPU）**。
* **無原生記憶體管理**：硬體只提供一塊連續的 16-bit 實體記憶體，沒有 MMU（記憶體管理單元），也無動態記憶體配置機制。
* **極簡 I/O 介面**：螢幕與鍵盤僅透過單純的「記憶體映射（Memory-Mapped I/O）」暴露給程式，沒有 GPU 繪圖指令，也沒有字型渲染硬體。

**Jack OS** 的核心使命，便是作為軟硬體之間的關鍵中介層（Middleware / Runtime Library），完全使用高階語言 Jack 撰寫，提供標準函式庫、動態記憶體管理、數學運算演算法與硬體驅動程式，使高階應用程式（如 Pong 遊戲、俄羅斯方塊）能夠在極簡的 Hack 硬體上流暢運行。

---

## 一、 系統整體架構與設計哲學

### 1. 系統定位與編譯連結模型
與現代具備搶佔式多工排程（Preemptive Multitasking）、虛擬記憶體分頁（Virtual Memory Paging）、系統呼叫中斷（Syscall Interrupts）與核心/使用者權限隔離（Kernel/User Mode）的作業系統不同，Jack OS 是一個**單執行緒、無檔案系統、無中斷機制、與應用程式靜態連結的單體式執行期系統（Monolithic Runtime OS）**：

1. **語言自舉（Bootstrapping）**：Jack OS 的 8 個核心模組全部以 Jack 語言撰寫（`*.jack`）。
2. **統一編譯管線**：在使用者開發應用程式（例如 `Main.jack` 與 `Ball.jack`）時，必須將 OS 的 8 個 `.jack` 檔案複製到同一個專案目錄下。Jack Compiler 會將**所有應用程式與 OS 原始碼**一視同仁地編譯為 VM 中介碼（`*.vm`）。
3. **靜態連結與載入**：VM Translator 接著將該目錄下所有的 `.vm` 檔案合併轉譯為單一的 Hack 組合語言檔案（`.asm`），再透過 Assembler 轉為機器碼（`.hack`）燒錄進 ROM 中執行。因此，OS 函式呼叫在底層本質上就是標準的 VM `call` 指令。

### 2. 演算法時間複雜度設計準則
Hack CPU 是一個 16-bit 單週期/多週期處理器，沒有硬體乘除法指令。若在軟體層實作運算時採用直覺的「累加暴力法」，效能將會災難性地崩潰。例如：計算 $30000 \times 20000$ 若用連加，需執行 $20000$ 次迴圈；計算 $32767 / 1$ 若用連減，需執行 $32767$ 次迴圈。

因此，Jack OS 的核心設計準則為：**所有底層數學與圖形演算法的時間複雜度，必須與「數值的大小（Value, $V$）」無關，而僅與「資料的位元寬度（Bit-width, $n = 16$）」成正比，即 $O(n)$ 或 $O(\log V)$**。

### 3. Hack 16-bit 平台實體記憶體配置圖（Memory Map）
Hack 平台擁有 $32\text{K}$ Words（$32,768 \times 16\text{-bit}$）的資料記憶體（RAM，位址 `0` 至 `32767`）。Jack OS 透過精確劃分這些位址空間，建立起完整的執行期環境：

| 記憶體位址區間 (Decimal) | 十六進位區間 (Hex) | 容量 (Words) | 區段名稱 | 運作機制與管理責任者 |
| :--- | :--- | :--- | :--- | :--- |
| `0` ~ `15` | `0x0000` ~ `0x000F` | 16 | **虛擬暫存器區** | `R0`(`SP`), `R1`(`LCL`), `R2`(`ARG`), `R3`(`THIS`), `R4`(`THAT`), `R5`-`R12`(Temp), `R13`-`R15`(VM 內部通用暫存器)。 |
| `16` ~ `255` | `0x0010` ~ `0x00FF` | 240 | **靜態變數區 (Static)** | 存放所有 `.vm` 檔案（包含 OS 各類別與使用者類別）的 `static` 變數。 |
| `256` ~ `2047` | `0x0100` ~ `0x07FF` | 1,792 | **系統堆疊區 (Stack)** | 存放函式呼叫框架（Call Frame）、返回位址、參數與區域變數，由 `SP` 指標控制向上增長。 |
| `2048` ~ `16383` | `0x0800` ~ `0x3FFF` | 14,336 | **動態堆積區 (Heap)** | **由 `Memory.jack` 接管**。存放所有透過 `new` 建構的物件實例（Object Instances）與動態陣列（Arrays）。 |
| `16384` ~ `24575` | `0x4000` ~ `0x5FFF` | 8,192 | **螢幕映射區 (Screen)** | **由 `Screen.jack` 與 `Output.jack` 接管**。對應 $512 \times 256$ 單色顯示器（共 $131,072$ bits）。 |
| `24576` | `0x6000` | 1 | **鍵盤映射區 (Keyboard)** | **由 `Keyboard.jack` 接管**。唯讀暫存器，即時反映目前鍵盤按下的 ASCII 鍵碼。 |
| `24577` ~ `32767` | `0x6001` ~ `0x7FFF` | 8,191 | **保留/未使用區** | 實體 RAM 剩餘空間，標準 Hack 架構中未分配用途。 |

---

## 二、 八大核心模組設計與演算法深度解析

Jack OS 由以下 8 個標準類別組成，彼此之間存在嚴格的初始化相依性與呼叫層級。

### 1. 系統生命週期與控制：`Sys.jack`

`Sys` 是整個軟體系統的總指揮官，負責硬體重置後的環境初始化、程式執行入口轉交、時間延遲與異常錯誤停機。

#### (1) 開機啟動流程（Boot Sequence - `Sys.init`）
當 Hack 電腦通電或按下 Reset 鍵時，硬體會將程式計數器（PC）歸零。ROM 位址 `0` 處由 VM Translator 寫入了啟動引導碼（Bootstrap Code）：設定堆疊指標 `SP = 256`，並執行 `call Sys.init 0`。
`Sys.init()` 必須依照嚴格的相依順序喚醒各個系統模組：
1. `do Memory.init();` — **必須最先執行**，因為後續模組在初始化時可能需要配置陣列（`Array.new`）。
2. `do Math.init();` — 建立 2 的冪次方查找表（內部會呼叫 `Array.new(16)`，故依賴 `Memory`）。
3. `do Screen.init();` — 初始化預設畫筆顏色（黑色）與螢幕狀態。
4. `do Output.init();` — 初始化點陣字型表（內部配置大量 `Array`，依賴 `Memory`）並將游標歸零至 `(0, 0)`。
5. `do Keyboard.init();` — 初始化鍵盤驅動狀態。
6. `do Main.main();` — 將控制權正式移交給使用者應用程式的進入點。
7. `do Sys.halt();` — 當 `Main.main()` 執行完畢返回後，進入無窮迴圈 `while (true) {}`，防止 CPU 繼續往下讀取未知的 ROM 指令而當機。

#### (2) 軟體忙碌等待延遲（`Sys.wait(duration)`）
Hack 硬體沒有提供可程式化間隔計時器（PIT）或時脈中斷。為了實現毫秒級延遲（例如控制遊戲幀率），`Sys.wait` 採用雙層空迴圈（Busy-Waiting）消耗 CPU 週期：
* 外層迴圈執行 `duration` 次。
* 內層迴圈執行一個經過經驗校準的常數（例如在標準模擬器上約為 `50` ~ `200` 次迭代），使每次外層迭代耗時約 1 毫秒。
* 若傳入 `duration < 0`，則觸發系統錯誤碼 `1`（`Sys.error(1)`）。

#### (3) 系統錯誤碼規範（`Sys.error(errorCode)`）
當任何 OS 模組偵測到非法操作時，會呼叫 `Sys.error(code)`，在螢幕上印出 `"ERR<code>"` 並立即呼叫 `Sys.halt()` 終止系統。標準錯誤碼定義如下：
* `ERR1`: `Sys.wait` 接收到負數延遲時間。
* `ERR2`: `Array.new` 接收到非正數陣列大小（`size <= 0`）。
* `ERR3`: `Math.divide` 發生除以零（`y == 0`）。
* `ERR4`: `Math.sqrt` 接收到負數輸入（`x < 0`）。
* `ERR5`: `Memory.alloc` 接收到非正數配置大小（`size <= 0`）。
* `ERR6`: `Memory.alloc` 發生堆積記憶體不足（Heap Overflow / Out of Memory）。
* `ERR7` ~ `ERR20`: 分別對應 `Screen` 座標越界、`String` 容量溢位與字元索引越界、`Output` 游標越界等異常。

---

### 2. 記憶體管理與指標模擬：`Memory.jack`

`Memory` 模組是整個 Jack OS 最精妙的部分，它解決了兩個核心難題：**如何在沒有指標（Pointer）的高階語言中直接讀寫任意實體記憶體？** 以及 **如何高效管理 14K 的 Heap 動態空間？**

#### (1) 「零基底陣列」指標駭客技巧（`peek` 與 `poke`）
在 Jack 語言的型別系統中，陣列變數（`Array`）在底層其實就是一個儲存「記憶體起始位址」的 16-bit 整數，且編譯器不進行陣列邊界檢查。`Memory` 模組宣告了一個靜態變數 `static Array ram;`，並在 `Memory.init()` 中執行：
```jack
let ram = 0;
```
當程式碼執行 `ram[address]` 時，Jack 編譯器產生的 VM 指令會計算 `0 + address`，並透過 `THAT` 指標存取該位址。這賦予了高階語言直接操控硬體的「上帝視角」：
* `function int peek(int address)`: 直接執行 `return ram[address];`，讀取實體 RAM 位址 `address` 的 16-bit 數值。
* `function void poke(int address, int value)`: 直接執行 `let ram[address] = value;`，將 `value` 寫入實體 RAM 位址 `address`。

#### (2) Heap 動態記憶體配置演算法（`alloc` 與 `deAlloc`）
Heap 位於 `2048` 至 `16383`（總大小 `14,336` Words）。`Memory` 使用**顯式空閒鏈結串列（Explicit Free List）**來管理所有尚未配置的記憶體區塊。

* **區塊資料結構（Block Layout）**：
  每一個空閒區塊（Free Block）在記憶體中都包含 2 個 Words 的標頭（Header）與緊隨其後的可用資料區（Data Segment）：
  * `block[0]` (`next`): 指向下一個空閒區塊的起始位址（若為串列尾端則為 `0` 或 `null`）。
  * `block[1]` (`size`): 記錄該區塊**目前可用的資料區大小**（不包含標頭的 2 Words，或包含標頭視實作慣例而定，以下以「包含標頭的總大小」說明）。
  * 初始化時，整個 Heap 是一個單一的巨大空閒區塊：`freeList = 2048`，`ram[2048] = 0`（無下一個區塊），`ram[2049] = 14336`（總容量）。

* **配置流程 `Memory.alloc(int size)`**：
  1. 檢查 `size <= 0`，若是則呼叫 `Sys.error(5)`。
  2. 計算實際需要的區塊總大小：`totalSize = size + 2`（額外 2 Words 用於儲存未來被釋放時所需的標頭資訊）。
  3. 遍歷 `freeList` 尋找可用區塊。常見策略有兩種：
     * **First-Fit（首次適配）**：找到第一個滿足 `block.size >= totalSize` 的區塊即停止，速度最快。
     * **Best-Fit（最佳適配）**：遍歷整個串列，尋找 `block.size >= totalSize` 且差值最小的區塊，能有效減少外部碎片（External Fragmentation）。
  4. **切割區塊（Splitting）**：假設找到的區塊起始位址為 `currBlock`，其總大小為 `currSize`。為了避免修改鏈結串列的前驅指標，最優雅的做法是**從該區塊的「尾端」切出所需空間**：
     * 更新剩餘空閒區塊的大小：`currBlock[1] = currSize - totalSize`。
     * 計算新配置區塊的起始位址：`newBlock = currBlock + currSize - totalSize`。
     * 設定新區塊的標頭：`newBlock[0] = 0`（或 `null`），`newBlock[1] = totalSize`（記錄此物件佔用的總大小，供日後 `deAlloc` 使用）。
     * **回傳資料區位址**：`return newBlock + 2;`（應用程式拿到的指標直接指向資料區，完全不知道前面藏了 2 Words 的標頭）。
  5. 若遍歷完整個 `freeList` 都找不到足夠空間，呼叫 `Sys.error(6)`。

* **釋放流程 `Memory.deAlloc(Array object)`**：
  1. 透過指標偏移找回該物件的標頭起始位址：`block = object - 2`。
  2. 將 `block` 重新插回 `freeList` 的前端（時間複雜度 $O(1)$）：
     ```jack
     let block[0] = freeList;
     let freeList = block;
     ```
  3. *(進階最佳化 - 碎片合併 Coalescing)*：在進階實作中，可依記憶體位址順序維護 `freeList`，當釋放區塊與前後相鄰的空閒區塊位址連續時（`block + block[1] == nextBlock`），將兩者合併為一個大區塊，避免長期執行後因碎片化導致配置失敗。

---

### 3. 高效整數數學庫：`Math.jack`

Jack 語言的所有算術運算子 `*` 與 `/` 都會被編譯器直接轉譯為 `call Math.multiply 2` 與 `call Math.divide 2`。

#### (1) 位元遮罩查找表（`twoToThe`）
為了快速檢測 16-bit 整數的第 $j$ 個位元（$0 \le j \le 15$）是否為 `1`，`Math.init()` 預先計算並儲存了 $2^0$ 至 $2^{15}$：
* `twoToThe[0] = 1` (`0000000000000001`)
* `twoToThe[1] = 2` (`0000000000000010`)
* ...
* `twoToThe[14] = 16384` (`0100000000000000`)
* `twoToThe[15] = -32768` (`1000000000000000`，在 16-bit 二補數中代表 $-32768$)

輔助函式 `bit(int x, int j)` 只需執行一個位元 AND 運算：`return ~((x & twoToThe[j]) = 0);`，即可在 $O(1)$ 時間內判斷 `x` 的第 `j` 位元是否為 `1`。

#### (2) 移位相加乘法（`Math.multiply(int x, int y)`）
模擬硬體乘法器的原理，將乘數 $y$ 拆解為二進位表示 $y = \sum_{j=0}^{15} b_j 2^j$，則 $x \cdot y = \sum_{j=0}^{15} b_j (x \cdot 2^j)$：
```jack
// 核心演算法邏輯（時間複雜度固定為 16 次迴圈）
let sum = 0;
let shiftedX = x;
let j = 0;
while (j < 16) {
    if (Math.bit(y, j)) {
        let sum = sum + shiftedX;
    }
    let shiftedX = shiftedX + shiftedX; // 透過自我相加實現左移 1 位 (x * 2)
    let j = j + 1;
}
return sum;
```
此演算法在 16-bit 二補數系統下**自動支援負數乘法**（無需額外處理正負號），且永遠只需執行 16 次加法與位元檢查。

#### (3) 遞迴倍增除法（`Math.divide(int x, int y)`）
1. 先檢查 `y == 0`（觸發 `Sys.error(3)`），並記錄結果的正負號（若 `x` 與 `y` 異號則為負），接著將 `x` 與 `y` 轉為絕對值處理。
2. 核心遞迴邏輯 `dividePositive(x, y)`：
   * **終止條件**：若 `y > x` 或 `y < 0`（代表上一層遞迴將 `y` 乘以 2 時發生了 16-bit 整數溢位變成負數），直接回傳 `0`。
   * **遞迴步驟**：計算 `q = dividePositive(x, y + y)`（嘗試用 $2y$ 去除 $x$）。
   * **回溯判斷**：透過 `x - (2 * q * y)` 檢查餘數是否還夠容納一個 `y`：
     * 若 `(x - (2 * q * y)) < y`，代表商數就是 `2 * q`。
     * 否則，代表還可以再減去一個 `y`，商數為 `(2 * q) + 1`。
   * *(效能提示)*：為了避免在每層遞迴中重複呼叫耗時的 `Math.multiply`，實作時通常會用靜態變數累計 `2 * q * y` 的值，使整個除法完全只用加法與減法在 $O(\log x) \le 16$ 步內完成！

#### (4) 二分位元試探開根號（`Math.sqrt(int x)`）
求 $y = \lfloor \sqrt{x} \rfloor$（其中 $0 \le x \le 32767$）。由於 $x < 2^{16}$，其平方根必然滿足 $0 \le y < 2^8$（即 $y$ 最多只有 8 個有效位元，範圍 `0` ~ `181`）。
演算法從最高有效位元 $j = 7$ 開始向下試探至 $j = 0$：
```jack
let y = 0;
let j = 7; // (16 / 2) - 1
while (~(j < 0)) {
    let approx = y + twoToThe[j];
    let approxSquared = approx * approx;
    // 關鍵細節：必須檢查 approxSquared > 0，防止當 approx >= 182 時平方發生 16-bit 溢位變成負數！
    if (~(approxSquared > x) & (approxSquared > 0)) {
        let y = approx;
    }
    let j = j - 1;
}
return y;
```
此演算法僅需固定 **8 次迴圈**，即可精確求出任意 16-bit 非負整數的整數平方根。

---

### 4. 基礎資料結構：`Array.jack` 與 `String.jack`

#### (1) `Array.jack`
`Array` 類別沒有任何欄位變數，純粹作為動態記憶體配置的物件導向介面：
* `function Array new(int size)`: 檢查 `size <= 0`（報錯 `ERR2`），直接回傳 `Memory.alloc(size)`。
* `method void dispose()`: 直接呼叫 `Memory.deAlloc(this)`，釋放陣列佔用的 Heap 空間。

#### (2) `String.jack`
Jack 的字串是可變（Mutable）的物件，內部包含三個欄位：`Array str`（字元陣列）、`int maxLen`（最大容量）與 `int len`（目前字串長度）。
* **字串轉整數（`intValue()`）**：
  從索引 `0` 開始掃描字元（若首字元為 `'-'` 則標記負號並從索引 `1` 開始）。只要字元 ASCII 碼介於 `48` (`'0'`) 與 `57` (`'9'`) 之間，便執行 `val = (val * 10) + (c - 48)`，遇到非數字字元即停止並回傳結果。
* **整數轉字串（`setInt(int val)`）**：
  將字串長度歸零（`len = 0`）。若 `val < 0`，先附加 `'-'` 並將 `val` 取絕對值。接著透過遞迴函式 `int2String(int n)` 拆解數字：
  ```jack
  let lastDigit = n - ((n / 10) * 10); // 計算 n % 10
  let c = lastDigit + 48;              // 轉為 ASCII 字元
  if (n < 10) {
      do appendChar(c);                // 最高位數，最先寫入字串
  } else {
      do int2String(n / 10);           // 先遞迴處理高位數
      do appendChar(c);                // 回溯時再寫入低位數
  }
  ```
  透過遞迴堆疊的特性，巧妙地將原本「由低位到高位」拆解出的數字，反轉為「由高位到低位」寫入字串緩衝區。

---

### 5. 單色圖形顯示器驅動：`Screen.jack`

Hack 螢幕解析度為 **512 像素寬（$x \in [0, 511]$） $\times$ 256 像素高（$y \in [0, 255]$）**，左上角為原點 `(0, 0)`。

#### (1) 記憶體映射數學公式與位元操作（`drawPixel`）
螢幕記憶體起始於 `16384`（`0x4000`）。每一橫列有 512 個像素，因為每個 RAM Word 為 16 bits，所以**每一橫列佔用 $512 / 16 = 32$ 個連續的 Words**。
對於任意座標 $(x, y)$：
1. **目標記憶體位址**：
   $$\text{address} = 16384 + (y \times 32) + (x / 16)$$
   *(最佳化提示：`y * 32` 可透過連續 5 次左移計算，或直接使用 `y * 32`)*
2. **目標位元位置（Bit Offset）**：
   $$\text{bit} = x \bmod 16 = x - ((x / 16) \times 16)$$
   *(注意：在 Hack 硬體規格中，螢幕每個 Word 的**最低有效位元（LSB, bit 0）**對應最左側的像素，**最高有效位元（MSB, bit 15）**對應最右側的像素！)*
3. **讀-改-寫（Read-Modify-Write）**：
   * 讀取目前 Word 值：`value = Memory.peek(address)`
   * 若目前畫筆顏色為**黑色（`color == true`）**：使用 Bitwise OR 將該 bit 設為 `1` $\rightarrow$ `value = value | twoToThe[bit]`
   * 若目前畫筆顏色為**白色（`color == false`）**：使用 Bitwise AND 與反相遮罩將該 bit 設為 `0` $\rightarrow$ `value = value & (~twoToThe[bit])`
   * 寫回記憶體：`do Memory.poke(address, value)`

#### (2) 幾何繪圖最佳化演算法
* **水平線最佳化（`drawHorizontalLine`）**：
  這是圖形系統效能的關鍵（因為矩形填滿與圓形繪製都依賴水平線）。若逐點呼叫 `drawPixel`，畫一條 512 像素的線需要 512 次記憶體讀寫與除法。最佳化實作會判斷：當線段跨越多個完整的 16-bit Word 邊界時，直接執行 `Memory.poke(address, -1)`（`0xFFFF`，全黑）或 `Memory.poke(address, 0)`（`0x0000`，全白），一次寫入 16 個像素，效能提升高達 16 倍！
* **Bresenham 整數直線演算法（`drawLine`）**：
  對於斜線 $(x_1, y_1)$ 到 $(x_2, y_2)$，設 $dx = |x_2 - x_1|$，$dy = |y_2 - y_1|$。我們希望在迴圈中決定「往水平走一步（`a = a + 1`）」還是「往垂直走一步（`b = b + 1`）」，使得移動軌跡最貼近理想斜率 $\frac{b}{a} \approx \frac{dy}{dx}$。
  * 數學推導：條件 $\frac{b}{a} < \frac{dy}{dx}$ 兩邊同乘 $a \cdot dx$，等價於 $b \cdot dx < a \cdot dy$，即 $a \cdot dy - b \cdot dx > 0$。
  * 令決策變數 $\text{diff} = a \cdot dy - b \cdot dx$（初始值 $\text{diff} = 0$）：
    * 當 $\text{diff} < 0$ 時：水平前進一格（`a = a + 1`），此時 $\text{diff}$ 隨之增加 `dy`（`diff = diff + dy`）。
    * 當 $\text{diff} \ge 0$ 時：垂直前進一格（`b = b + 1`），此時 $\text{diff}$ 隨之減少 `dx`（`diff = diff - dx`）。
  * **優勢**：整個迴圈完全消除了乘法與除法，僅用整數加減法即可精確繪製任意角度的直線！
* **畢氏定理掃描線畫圓（`drawCircle(x, y, r)`）**：
  限制半徑 $r \le 181$（防止 $r^2$ 超過 16-bit 整數上限 `32767`）。
  迴圈讓垂直偏移量 $dy$ 從 $-r$ 遞增至 $+r$：
  1. 計算該水平掃描線的半弦長：$dx = \text{Math.sqrt}((r \times r) - (dy \times dy))$。
  2. 直接呼叫高速水平線繪製函式：`do drawHorizontalLine(x - dx, x + dx, y + dy)`。
  透過呼叫底層的整字組寫入水平線，能在極短時間內繪製出實心圓形。

---

### 6. 文字終端機與點陣字型引擎：`Output.jack`

Hack 硬體沒有文字模式（Text Mode），所有文字都必須當作圖形像素畫在螢幕上。`Output` 模組在 $512 \times 256$ 的畫布上劃分出一個 **23 列（Rows, `0`~`22`） $\times$ 64 行（Columns, `0`~`63`）** 的文字網格：
* **字元格尺寸**：每個字元佔用 **8 像素寬 $\times$ 11 像素高**（$64 \times 8 = 512$ 像素寬；$23 \times 11 = 253$ 像素高，底部保留 3 像素邊距）。
* **字型儲存結構（Bitmap Font）**：`Output.init()` 建立一個長度為 127 的陣列 `charMaps`，為每個 ASCII 字元（`32` 空白鍵至 `126` `'~'`）配置一個長度為 11 的整數陣列。每個整數的低 8 位元（Bits 0~7）代表該字元某一橫列的像素分佈（`1` 為黑點，`0` 為白底）。
* **高效字元渲染（`printChar(char c)`）**：
  當要印出字元 `c` 於目前游標 `(cursorRow, cursorCol)` 時：
  1. 計算該字元在螢幕記憶體中的起始位址：`address = 16384 + (cursorRow * 11 * 32) + (cursorCol / 2)`。
  2. **偶數行與奇數行對齊技巧**：因為每個字元寬 8 bits，而螢幕記憶體每個 Word 為 16 bits，所以**每 2 個相鄰的字元剛好共用同一個 RAM Word**！
     * 若 `cursorCol` 為**偶數**：字元寫入該 Word 的**低位元組（Low Byte, bits 0~7）**，保留高位元組不變。
     * 若 `cursorCol` 為**奇數**：字元數值先左移 8 位（乘以 256），寫入該 Word 的**高位元組（High Byte, bits 8~15）**，保留低位元組不變。
  3. 透過迴圈將字型陣列的 11 個橫列依序寫入 `address`、`address + 32`、`address + 64`...，完成後將 `cursorCol` 加 1（若達 `64` 則歸零並將 `cursorRow` 加 1）。

---

### 7. 鍵盤輸入驅動：`Keyboard.jack`

鍵盤硬體直接連接到實體記憶體位址 `24576`（`0x6000`）。

* **即時輪詢（`keyPressed()`）**：
  執行 `return Memory.peek(24576);`。當沒有任何按鍵被按下時，該位址的值為 `0`；當按鍵被按下時，硬體立即將對應的鍵碼寫入該位址。
  * **特殊鍵碼對照**：`NewLine` (Enter) = `128`、`BackSpace` = `129`、左方向鍵 = `130`、上方向鍵 = `131`、右方向鍵 = `132`、下方向鍵 = `133`、`Home` = `134`、`End` = `135`、`PageUp` = `136`、`PageDown` = `137`、`Insert` = `138`、`Delete` = `139`、`ESC` = `140`、`F1`~`F12` = `141`~`152`。
* **防彈跳與阻塞式單字元讀取（`readChar()`）**：
  由於 CPU 執行速度遠快於人類手指按壓鍵盤的速度，若直接讀取 `keyPressed()`，按一次鍵可能會被程式讀取數千次。因此 `readChar()` 實作了完整的狀態機握手：
  1. 在游標位置顯示一個黑色方塊作為輸入提示游標。
  2. `while (Keyboard.keyPressed() = 0) {}` — **等待按鍵按下**。
  3. `let c = Keyboard.keyPressed();` — 鎖定並記錄按下的字元碼。
  4. `while (~(Keyboard.keyPressed() = 0)) {}` — **等待按鍵完全放開**（防止連發）。
  5. 清除方塊游標，呼叫 `Output.printChar(c)` 將字元回顯（Echo）到螢幕上，最後回傳 `c`。
* **行緩衝與退格處理（`readLine(String message)`）**：
  1. 先印出提示訊息 `message`，並建立一個預設容量（例如 64 字元）的 `String` 物件。
  2. 進入無窮迴圈呼叫 `c = Keyboard.readChar()`：
     * 若 `c == 128`（NewLine）：呼叫 `Output.println()` 換行，並回傳累積的字串。
     * 若 `c == 129`（BackSpace）：若目前字串長度大於 0，呼叫 `str.eraseLastChar()` 刪除緩衝區最後一個字元，並呼叫 `Output.backSpace()` 將螢幕游標退回一格並抹除舊字元。
     * 否則：呼叫 `str.appendChar(c)` 將字元加入字串尾端。

---

## 三、 完整應用程式執行生命週期範例

以下追蹤一個標準 Jack 應用程式（如 `Pong` 遊戲）從開機到結束的完整跨模組互動軌跡：

```text
[硬體 Reset] PC = 0
   │
   ▼
[ROM Bootstrap] 設定 SP = 256 ──► call Sys.init
   │
   ├─► Memory.init()   : 設定 ram = 0；在位址 2048 建立初始 freeList (size = 14336)
   ├─► Math.init()     : 呼叫 Array.new(16) ──► Memory.alloc(16) 配置 twoToThe 陣列
   ├─► Screen.init()   : 設定預設畫筆 color = true (黑)
   ├─► Output.init()   : 配置 charMaps 點陣字型表；設定游標 (0, 0)
   ├─► Keyboard.init() : 初始化鍵盤狀態
   │
   ▼
[進入使用者程式] call Main.main
   │
   ├─► 遊戲初始化：呼叫 PongGame.newInstance() ──► Memory.alloc() 配置遊戲物件與球拍
   ├─► 繪製邊界：呼叫 Screen.drawRectangle() ──► 計算位址 16384 + offset，寫入 VRAM
   │
   ├─► [遊戲主迴圈 Loop]
   │     ├─► 讀取輸入：Keyboard.keyPressed() ──► Memory.peek(24576) 偵測左右方向鍵 (130/132)
   │     ├─► 物理運算：Math.multiply() / Math.divide() 計算球體反彈軌跡
   │     ├─► 畫面更新：Screen.setColor(false) 擦除舊位置 ──► Screen.setColor(true) 繪製新位置
   │     ├─► 分數顯示：Output.moveCursor() ──► Output.printInt() 查字型表寫入 VRAM
   │     └─► 幀率控制：Sys.wait(5) 執行空迴圈延遲 5ms
   │
   ▼
[遊戲結束] Main.main() 返回至 Sys.init
   │
   ▼
[安全停機] Sys.halt() ──► 進入 while(true) 無窮迴圈，系統穩定結束
```

---

## 四、 專案檔案結構與 API 速查表

```text
nand2tetris/12/
├── Sys.jack        # 系統控制：init(), halt(), wait(duration), error(errorCode)
├── Memory.jack     # 記憶體管理：init(), peek(addr), poke(addr, val), alloc(size), deAlloc(obj)
├── Math.jack       # 數學函式庫：init(), abs(x), multiply(x, y), divide(x, y), min(x, y), max(x, y), sqrt(x)
├── Array.jack      # 陣列封裝：new(size), dispose()
├── String.jack     # 字串處理：new(maxLen), dispose(), length(), charAt(j), setCharAt(j, c), appendChar(c), eraseLastChar(), intValue(), setInt(val), backSpace(), doubleQuote(), newLine()
├── Screen.jack     # 圖形驅動：init(), clearScreen(), setColor(b), drawPixel(x, y), drawLine(x1, y1, x2, y2), drawRectangle(x1, y1, x2, y2), drawCircle(x, y, r)
├── Output.jack     # 文字終端機：init(), moveCursor(i, j), printChar(c), printString(s), printInt(i), println(), backSpace()
└── Keyboard.jack   # 鍵盤驅動：init(), keyPressed(), readChar(), readLine(message), readInt(message)
```

---

## 五、 開發與測試驗證流程

在 Nand2Tetris 官方環境中，為了避免個別模組的 Bug 互相干擾，OS 的開發與測試採用**「逐一替換隔離測試法」**：

1. **準備測試環境**：每個 OS 模組（例如 `MathTest`、`MemoryTest`、`ScreenTest`）都附帶一個專門的測試主程式（`Main.jack`）。
2. **混合編譯**：將你撰寫的單一模組（例如 `Math.jack`）放入 `MathTest/` 目錄中，並使用 Jack Compiler 將該目錄編譯為 `.vm` 檔案。
3. **執行 VM 模擬器**：開啟 **VMEmulator** 並載入 `MathTest/` 目錄。此時，你撰寫的 `Math.vm` 會被載入，而其他尚未實作的 OS 類別（如 `Memory`、`Output`、`Sys`）會由 VMEmulator 內建的原生 Java 版本自動補齊（Built-in OS implementations）。
4. **全系統整合測試**：當 8 個模組各自通過單元測試後，將所有 8 個 `.jack` 檔案與經典的 `Pong` 遊戲原始碼放在同一個資料夾下編譯，若能在 VMEmulator（關閉 Built-in OS 選項）或 CPUEmulator 中流暢遊玩 Pong 遊戲，即代表整套 Jack OS 開發成功！