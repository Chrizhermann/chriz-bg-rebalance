-- Chriz Easy BG: Honestman Ironman journal, run-isolated protected backups, and save/load guards.
-- Never deletes player saves. Non-combat crashes incur zero penalty.
CBRIRN = CBRIRN or {}
CBRIRN.core = true
CBRIRN.core = true
CBRIRN.INTERVAL_SECONDS = 900 -- 15 minutes rolling interval backup
CBRIRN.RUN_MARKER_FILE = "cebg_run_id.txt"
CBRIRN.PENDING_TIMEOUT_SECONDS = 15
CBRIRN.COMBAT_LEASE_SECONDS = 15
CBRIRN._origIoOpen = CBRIRN._origIoOpen or ((type(io) == "table" and type(io.open) == "function") and io.open or nil)

local function _nowEpoch()
    if type(CBRIRN._clockOverride) == "function" then
        return tonumber(CBRIRN._clockOverride()) or 0
    end
    if type(os) == "table" and type(os.time) == "function" then
        return tonumber(os.time()) or 0
    end
    return 0
end

local _MAX_JOURNAL_INT = 9007199254740991 -- 2^53 - 1

CBRIRN._sessionSalt = CBRIRN._sessionSalt or string.format("%s_%d", tostring({}):gsub("[^A-Za-z0-9]", ""), _nowEpoch())
local function _sessionTag()
    CBRIRN._opSeq = (CBRIRN._opSeq or 0) + 1
    return CBRIRN._sessionSalt .. "_" .. tostring(CBRIRN._opSeq)
end

local function _jsonEscape(s)
    s = tostring(s or "")
    local out = {}
    for i = 1, #s do
        local b = string.byte(s, i)
        if b == 34 then out[#out + 1] = '\\"'
        elseif b == 92 then out[#out + 1] = '\\\\'
        elseif b == 8 then out[#out + 1] = '\\b'
        elseif b == 9 then out[#out + 1] = '\\t'
        elseif b == 10 then out[#out + 1] = '\\n'
        elseif b == 12 then out[#out + 1] = '\\f'
        elseif b == 13 then out[#out + 1] = '\\r'
        elseif b < 32 then out[#out + 1] = string.format('\\u%04x', b)
        else out[#out + 1] = string.sub(s, i, i)
        end
    end
    return table.concat(out)
end

function CBRIRN.EncodeJson(v)
    local t = type(v)
    if v == nil then return "null" end
    if t == "boolean" then return v and "true" or "false" end
    if t == "number" then
        if v ~= v or v == math.huge or v == -math.huge then return "0" end
        if math.floor(v) == v and v >= -_MAX_JOURNAL_INT and v <= _MAX_JOURNAL_INT then
            return string.format("%.0f", v)
        end
        return tostring(v)
    end
    if t == "string" then return '"' .. _jsonEscape(v) .. '"' end
    if t == "table" then
        local isArr = true
        local maxIdx = 0
        local count = 0
        for k, _ in pairs(v) do
            if type(k) ~= "number" or k < 1 or math.floor(k) ~= k then
                isArr = false
                break
            end
            if k > maxIdx then maxIdx = k end
            count = count + 1
        end
        local mt = getmetatable(v)
        if isArr and maxIdx == count then
            if count == 0 and type(mt) == "table" and mt.__json_object then
                return "{}"
            end
            local parts = {}
            for i = 1, maxIdx do
                parts[#parts + 1] = CBRIRN.EncodeJson(v[i])
            end
            return "[" .. table.concat(parts, ",") .. "]"
        end
        local keys = {}
        for k, _ in pairs(v) do
            keys[#keys + 1] = tostring(k)
        end
        table.sort(keys)
        local parts = {}
        for _, k in ipairs(keys) do
            parts[#parts + 1] = '"' .. _jsonEscape(k) .. '":' .. CBRIRN.EncodeJson(v[k])
        end
        return "{" .. table.concat(parts, ",") .. "}"
    end
    return '"' .. _jsonEscape(tostring(v)) .. '"'
end

function CBRIRN.DecodeJson(str)
    if type(str) ~= "string" or str == "" then return nil end
    local pos = 1
    local len = #str
    local JSON_NULL = {}
    local function fail() error("invalid_json", 0) end
    local function skipWs()
        while pos <= len do
            local b = string.byte(str, pos)
            if b == 32 or b == 9 or b == 10 or b == 13 then pos = pos + 1 else break end
        end
    end
    local parseValue
    local function parseString()
        if string.sub(str, pos, pos) ~= '"' then fail() end
        pos = pos + 1
        local out = {}
        while pos <= len do
            local b = string.byte(str, pos)
            local ch = string.sub(str, pos, pos)
            if ch == '"' then
                pos = pos + 1
                return table.concat(out)
            elseif ch == "\\" then
                pos = pos + 1
                if pos > len then fail() end
                local esc = string.sub(str, pos, pos)
                if esc == '"' or esc == "\\" or esc == "/" then out[#out + 1] = esc
                elseif esc == "n" then out[#out + 1] = "\n"
                elseif esc == "r" then out[#out + 1] = "\r"
                elseif esc == "t" then out[#out + 1] = "\t"
                elseif esc == "b" then out[#out + 1] = "\b"
                elseif esc == "f" then out[#out + 1] = "\f"
                elseif esc == "u" then
                    local hex = string.sub(str, pos + 1, pos + 4)
                    if #hex < 4 or not hex:match("^[0-9a-fA-F]+$") then fail() end
                    local cp = tonumber(hex, 16)
                    if cp < 0x80 then
                        out[#out + 1] = string.char(cp)
                    elseif cp < 0x800 then
                        out[#out + 1] = string.char(0xC0 + math.floor(cp / 64), 0x80 + (cp % 64))
                    elseif cp >= 0xD800 and cp <= 0xDBFF then
                        if string.sub(str, pos + 5, pos + 6) ~= "\\u" then fail() end
                        local loHex = string.sub(str, pos + 7, pos + 10)
                        if #loHex < 4 or not loHex:match("^[0-9a-fA-F]+$") then fail() end
                        local lo = tonumber(loHex, 16)
                        if lo < 0xDC00 or lo > 0xDFFF then fail() end
                        local full = 0x10000 + (cp - 0xD800) * 1024 + (lo - 0xDC00)
                        out[#out + 1] = string.char(
                            0xF0 + math.floor(full / 262144),
                            0x80 + (math.floor(full / 4096) % 64),
                            0x80 + (math.floor(full / 64) % 64),
                            0x80 + (full % 64)
                        )
                        pos = pos + 6
                    elseif cp >= 0xDC00 and cp <= 0xDFFF then
                        fail()
                    else
                        out[#out + 1] = string.char(
                            0xE0 + math.floor(cp / 4096),
                            0x80 + (math.floor(cp / 64) % 64),
                            0x80 + (cp % 64)
                        )
                    end
                    pos = pos + 4
                else
                    fail()
                end
                pos = pos + 1
            elseif b < 32 then
                fail()
            else
                out[#out + 1] = ch
                pos = pos + 1
            end
        end
        fail()
    end
    local function parseNumber()
        local startPos = pos
        if string.sub(str, pos, pos) == "-" then pos = pos + 1 end
        if pos > len then fail() end
        local d0 = string.sub(str, pos, pos)
        if d0 == "0" then
            pos = pos + 1
            if pos <= len and string.sub(str, pos, pos):match("^%d$") then fail() end
        elseif d0:match("^[1-9]$") then
            pos = pos + 1
            while pos <= len and string.sub(str, pos, pos):match("^%d$") do pos = pos + 1 end
        else
            fail()
        end
        if pos <= len and string.sub(str, pos, pos) == "." then
            pos = pos + 1
            if pos > len or not string.sub(str, pos, pos):match("^%d$") then fail() end
            while pos <= len and string.sub(str, pos, pos):match("^%d$") do pos = pos + 1 end
        end
        if pos <= len and (string.sub(str, pos, pos) == "e" or string.sub(str, pos, pos) == "E") then
            pos = pos + 1
            if pos <= len and (string.sub(str, pos, pos) == "+" or string.sub(str, pos, pos) == "-") then
                pos = pos + 1
            end
            if pos > len or not string.sub(str, pos, pos):match("^%d$") then fail() end
            while pos <= len and string.sub(str, pos, pos):match("^%d$") do pos = pos + 1 end
        end
        local rawNum = string.sub(str, startPos, pos - 1)
        local n = tonumber(rawNum)
        if n == nil or n ~= n or n == math.huge or n == -math.huge then fail() end
        local isExactNonNegIntTok = (rawNum:match("^%d+$") ~= nil)
            and n >= 0 and n <= _MAX_JOURNAL_INT and string.format("%.0f", n) == rawNum
        return n, isExactNonNegIntTok
    end
    local function parseArray()
        pos = pos + 1
        local arr = {}
        local arrIdx = 0
        local nulls = nil
        local nonInt = nil
        skipWs()
        if pos > len then fail() end
        if string.sub(str, pos, pos) == "]" then
            pos = pos + 1
            setmetatable(arr, { __json_array = true, __json_len = 0 })
            return arr
        end
        while pos <= len do
            local val, isExactInt = parseValue()
            arrIdx = arrIdx + 1
            if val == JSON_NULL then
                nulls = nulls or {}
                nulls[arrIdx] = true
            else
                arr[arrIdx] = val
                if type(val) == "number" and not isExactInt then
                    nonInt = nonInt or {}
                    nonInt[arrIdx] = true
                end
            end
            skipWs()
            if pos > len then fail() end
            local ch = string.sub(str, pos, pos)
            if ch == "," then
                pos = pos + 1
                skipWs()
            elseif ch == "]" then
                pos = pos + 1
                setmetatable(arr, { __json_array = true, __json_len = arrIdx, __json_nulls = nulls, __json_non_int = nonInt })
                return arr
            else
                fail()
            end
        end
        fail()
    end
    local function parseObject()
        pos = pos + 1
        local obj = {}
        local seenKeys = {}
        local nulls = nil
        local nonInt = nil
        skipWs()
        if pos > len then fail() end
        if string.sub(str, pos, pos) == "}" then
            pos = pos + 1
            setmetatable(obj, { __json_object = true })
            return obj
        end
        while pos <= len do
            skipWs()
            if pos > len or string.sub(str, pos, pos) ~= '"' then fail() end
            local k = parseString()
            if seenKeys[k] then fail() end
            seenKeys[k] = true
            skipWs()
            if pos > len or string.sub(str, pos, pos) ~= ":" then fail() end
            pos = pos + 1
            local val, isExactInt = parseValue()
            if val ~= JSON_NULL then
                obj[k] = val
                if type(val) == "number" and not isExactInt then
                    nonInt = nonInt or {}
                    nonInt[k] = true
                end
            else
                nulls = nulls or {}
                nulls[k] = true
            end
            skipWs()
            if pos > len then fail() end
            local ch = string.sub(str, pos, pos)
            if ch == "," then
                pos = pos + 1
                skipWs()
            elseif ch == "}" then
                pos = pos + 1
                setmetatable(obj, { __json_object = true, __json_nulls = nulls, __json_non_int = nonInt })
                return obj
            else
                fail()
            end
        end
        fail()
    end
    parseValue = function()
        skipWs()
        if pos > len then fail() end
        local ch = string.sub(str, pos, pos)
        if ch == '"' then return parseString()
        elseif ch == "{" then return parseObject()
        elseif ch == "[" then return parseArray()
        elseif string.sub(str, pos, pos + 3) == "true" then pos = pos + 4 return true
        elseif string.sub(str, pos, pos + 4) == "false" then pos = pos + 5 return false
        elseif string.sub(str, pos, pos + 3) == "null" then pos = pos + 4 return JSON_NULL
        else return parseNumber() end
    end
    local ok, res = pcall(function()
        local v = parseValue()
        skipWs()
        if pos <= len then fail() end
        if v == JSON_NULL then return nil end
        return v
    end)
    if ok then return res end
    return nil
end

local function _readExactOpenFile(f)
    if not f then return nil end
    local data, err = f:read("*a")
    f:close()
    if type(data) ~= "string" or err ~= nil then
        return nil
    end
    return data
end

local function _sep(path)
    return path:find("\\", 1, true) and "\\" or "/"
end

local function _winQuote(s)
    return '"' .. tostring(s):gsub('"', '') .. '"'
end

local function _safeId(id)
    local s = tostring(id or "run"):gsub("[^A-Za-z0-9_%-]", "_")
    if s == "" then return "run" end
    return s
end

local function _isWindowsPath(path)
    return path:find("\\", 1, true) ~= nil or path:match("^[A-Za-z]:") ~= nil
end

function CBRIRN.DetectEngineName()
    if type(CBRIRN._engineNameOverride) == "string" and CBRIRN._engineNameOverride ~= "" then
        return CBRIRN._engineNameOverride
    end
    if type(io) == "table" and type(io.open) == "function" then
        local f = io.open("engine.lua", "rb")
        if f then
            local content = _readExactOpenFile(f)
            local name = content and content:match('engine_name%s*=%s*"([^"]+)"') or nil
            if name and name ~= "" then return name end
        end
    end
    if type(_G.Infinity_GetINIString) == "function" then
        local ok, gameName = pcall(_G.Infinity_GetINIString, "Program Options", "Game Name", "")
        if ok and type(gameName) == "string" and gameName ~= "" then return gameName end
    end
    return "Baldur's Gate - Enhanced Edition Trilogy"
end

-- Single process-wide Win32 wide-char FFI table (R01, R19, R20).
-- Declares each cdef at most once per LuaJIT VM so repeated calls/reloads never exhaust CTypes.
local function _getWin32()
    local cached = _G._CBRIRN_WIN32_FFI
    if cached == false then return nil end
    if type(cached) == "table" then return cached end
    local okFfi, ffi = pcall(require, "ffi")
    if not okFfi or not ffi or ffi.os ~= "Windows" then
        _G._CBRIRN_WIN32_FFI = false
        return nil
    end
    local okInit, api = pcall(function()
        pcall(ffi.cdef, "typedef struct { uint32_t Data1; uint16_t Data2; uint16_t Data3; uint8_t Data4[8]; } CBRIRN_GUID;")
        pcall(ffi.cdef, "typedef struct { uint32_t dwFileAttributes; uint32_t ftCreationTime[2]; uint32_t ftLastAccessTime[2]; uint32_t ftLastWriteTime[2]; uint32_t nFileSizeHigh; uint32_t nFileSizeLow; } CBRIRN_FILE_ATTR_DATA;")
        pcall(ffi.cdef, "typedef struct { uint32_t dwFileAttributes; uint32_t ftCreationTime[2]; uint32_t ftLastAccessTime[2]; uint32_t ftLastWriteTime[2]; uint32_t nFileSizeHigh; uint32_t nFileSizeLow; uint32_t dwReserved0; uint32_t dwReserved1; uint16_t cFileName[260]; uint16_t cAlternateFileName[14]; } CBRIRN_WIN32_FIND_DATAW;")
        pcall(ffi.cdef, "typedef int32_t (__stdcall *CBRIRN_SHGetKnownFolderPath_t)(const void* rfid, uint32_t dwFlags, void* hToken, void** ppszPath);")
        pcall(ffi.cdef, "typedef void (__stdcall *CBRIRN_CoTaskMemFree_t)(void* pv);")
        pcall(ffi.cdef, "typedef int (__stdcall *CBRIRN_WideCharToMultiByte_t)(uint32_t CodePage, uint32_t dwFlags, const void* lpWideCharStr, int cchWideChar, char* lpMultiByteStr, int cbMultiByte, const char* lpDefaultChar, int* lpUsedDefaultChar);")
        pcall(ffi.cdef, "typedef int (__stdcall *CBRIRN_MultiByteToWideChar_t)(uint32_t CodePage, uint32_t dwFlags, const char* lpMultiByteStr, int cbMultiByte, void* lpWideCharStr, int cchWideChar);")
        pcall(ffi.cdef, "typedef uint32_t (__stdcall *CBRIRN_GetFileAttributesW_t)(const void* lpFileName);")
        pcall(ffi.cdef, "typedef int (__stdcall *CBRIRN_GetFileAttributesExW_t)(const void* lpFileName, int fInfoLevelId, void* lpFileInformation);")
        pcall(ffi.cdef, "typedef int (__stdcall *CBRIRN_CreateDirectoryW_t)(const void* lpPathName, void* lpSecurityAttributes);")
        pcall(ffi.cdef, "typedef int (__stdcall *CBRIRN_RemoveDirectoryW_t)(const void* lpPathName);")
        pcall(ffi.cdef, "typedef int (__stdcall *CBRIRN_DeleteFileW_t)(const void* lpFileName);")
        pcall(ffi.cdef, "typedef int (__stdcall *CBRIRN_MoveFileExW_t)(const void* lpExistingFileName, const void* lpNewFileName, uint32_t dwFlags);")
        pcall(ffi.cdef, "typedef void* (__stdcall *CBRIRN_CreateFileW_t)(const void* lpFileName, uint32_t dwDesiredAccess, uint32_t dwShareMode, void* lpSecurityAttributes, uint32_t dwCreationDisposition, uint32_t dwFlagsAndAttributes, void* hTemplateFile);")
        pcall(ffi.cdef, "typedef int (__stdcall *CBRIRN_ReadFile_t)(void* hFile, void* lpBuffer, uint32_t nNumberOfBytesToRead, uint32_t* lpNumberOfBytesRead, void* lpOverlapped);")
        pcall(ffi.cdef, "typedef int (__stdcall *CBRIRN_WriteFile_t)(void* hFile, const void* lpBuffer, uint32_t nNumberOfBytesToWrite, uint32_t* lpNumberOfBytesWritten, void* lpOverlapped);")
        pcall(ffi.cdef, "typedef int (__stdcall *CBRIRN_FlushFileBuffers_t)(void* hFile);")
        pcall(ffi.cdef, "typedef int (__stdcall *CBRIRN_CloseHandle_t)(void* hObject);")
        pcall(ffi.cdef, "typedef void* (__stdcall *CBRIRN_FindFirstFileW_t)(const void* lpFileName, void* lpFindFileData);")
        pcall(ffi.cdef, "typedef int (__stdcall *CBRIRN_FindNextFileW_t)(void* hFindFile, void* lpFindFileData);")
        pcall(ffi.cdef, "typedef int (__stdcall *CBRIRN_FindClose_t)(void* hFindFile);")
        pcall(ffi.cdef, "typedef uint32_t (__stdcall *CBRIRN_GetLastError_t)(void);")
        pcall(ffi.cdef, "long SHGetKnownFolderPath(const void* rfid, uint32_t dwFlags, void* hToken, uint16_t** ppszPath);")
        pcall(ffi.cdef, "void CoTaskMemFree(void* pv);")
        pcall(ffi.cdef, "int WideCharToMultiByte(uint32_t CodePage, uint32_t dwFlags, const uint16_t* lpWideCharStr, int cchWideChar, char* lpMultiByteStr, int cbMultiByte, const char* lpDefaultChar, int* lpUsedDefaultChar);")
        pcall(ffi.cdef, "int MultiByteToWideChar(uint32_t CodePage, uint32_t dwFlags, const char* lpMultiByteStr, int cbMultiByte, uint16_t* lpWideCharStr, int cchWideChar);")
        pcall(ffi.cdef, "uint32_t GetFileAttributesW(const uint16_t* lpFileName);")
        pcall(ffi.cdef, "int GetFileAttributesExW(const uint16_t* lpFileName, int fInfoLevelId, CBRIRN_FILE_ATTR_DATA* lpFileInformation);")
        pcall(ffi.cdef, "int CreateDirectoryW(const uint16_t* lpPathName, void* lpSecurityAttributes);")
        pcall(ffi.cdef, "int RemoveDirectoryW(const uint16_t* lpPathName);")
        pcall(ffi.cdef, "int DeleteFileW(const uint16_t* lpFileName);")
        pcall(ffi.cdef, "int MoveFileExW(const uint16_t* lpExistingFileName, const uint16_t* lpNewFileName, uint32_t dwFlags);")
        pcall(ffi.cdef, "void* CreateFileW(const uint16_t* lpFileName, uint32_t dwDesiredAccess, uint32_t dwShareMode, void* lpSecurityAttributes, uint32_t dwCreationDisposition, uint32_t dwFlagsAndAttributes, void* hTemplateFile);")
        pcall(ffi.cdef, "int ReadFile(void* hFile, void* lpBuffer, uint32_t nNumberOfBytesToRead, uint32_t* lpNumberOfBytesRead, void* lpOverlapped);")
        pcall(ffi.cdef, "int WriteFile(void* hFile, const void* lpBuffer, uint32_t nNumberOfBytesToWrite, uint32_t* lpNumberOfBytesWritten, void* lpOverlapped);")
        pcall(ffi.cdef, "int FlushFileBuffers(void* hFile);")
        pcall(ffi.cdef, "int CloseHandle(void* hObject);")
        pcall(ffi.cdef, "void* FindFirstFileW(const uint16_t* lpFileName, CBRIRN_WIN32_FIND_DATAW* lpFindFileData);")
        pcall(ffi.cdef, "int FindNextFileW(void* hFindFile, CBRIRN_WIN32_FIND_DATAW* lpFindFileData);")
        pcall(ffi.cdef, "int FindClose(void* hFindFile);")
        pcall(ffi.cdef, "uint32_t GetLastError(void);")

        local shell32 = ffi.load("shell32")
        local ole32 = ffi.load("ole32")
        local k32 = ffi.load("kernel32")
        local invalidHandle = ffi.cast("void*", -1)
        local w = {
            ffi = ffi,
            invalidHandle = invalidHandle,
            shGet = ffi.cast("CBRIRN_SHGetKnownFolderPath_t", shell32.SHGetKnownFolderPath),
            coFree = ffi.cast("CBRIRN_CoTaskMemFree_t", ole32.CoTaskMemFree),
            wc2mb = ffi.cast("CBRIRN_WideCharToMultiByte_t", k32.WideCharToMultiByte),
            mb2wc = ffi.cast("CBRIRN_MultiByteToWideChar_t", k32.MultiByteToWideChar),
            getAttr = ffi.cast("CBRIRN_GetFileAttributesW_t", k32.GetFileAttributesW),
            getAttrEx = ffi.cast("CBRIRN_GetFileAttributesExW_t", k32.GetFileAttributesExW),
            mkDir = ffi.cast("CBRIRN_CreateDirectoryW_t", k32.CreateDirectoryW),
            rmDir = ffi.cast("CBRIRN_RemoveDirectoryW_t", k32.RemoveDirectoryW),
            delFile = ffi.cast("CBRIRN_DeleteFileW_t", k32.DeleteFileW),
            moveEx = ffi.cast("CBRIRN_MoveFileExW_t", k32.MoveFileExW),
            createFile = ffi.cast("CBRIRN_CreateFileW_t", k32.CreateFileW),
            readFileRaw = ffi.cast("CBRIRN_ReadFile_t", k32.ReadFile),
            writeFileRaw = ffi.cast("CBRIRN_WriteFile_t", k32.WriteFile),
            flushBuffers = ffi.cast("CBRIRN_FlushFileBuffers_t", k32.FlushFileBuffers),
            closeHandle = ffi.cast("CBRIRN_CloseHandle_t", k32.CloseHandle),
            findFirst = ffi.cast("CBRIRN_FindFirstFileW_t", k32.FindFirstFileW),
            findNext = ffi.cast("CBRIRN_FindNextFileW_t", k32.FindNextFileW),
            findClose = ffi.cast("CBRIRN_FindClose_t", k32.FindClose),
            getErr = ffi.cast("CBRIRN_GetLastError_t", k32.GetLastError),
            docsDir = nil,
        }
        function w.toWide(u8)
            local s = tostring(u8 or ""):gsub("/", "\\")
            local n = w.mb2wc(65001, 0, s, -1, nil, 0)
            if n <= 0 then return nil end
            local buf = ffi.new("uint16_t[?]", n)
            if w.mb2wc(65001, 0, s, -1, buf, n) <= 0 then return nil end
            return buf
        end
        function w.fromWide(wPtr)
            local need = w.wc2mb(65001, 0, wPtr, -1, nil, 0, nil, nil)
            if need <= 1 then return nil end
            local buf = ffi.new("char[?]", need)
            local wrote = w.wc2mb(65001, 0, wPtr, -1, buf, need, nil, nil)
            if wrote <= 1 then return nil end
            return ffi.string(buf, wrote - 1)
        end
        function w.isValidHandle(h)
            return h ~= nil and h ~= w.invalidHandle
        end
        function w.getDocsDir()
            if type(w.docsDir) == "string" and w.docsDir ~= "" then return w.docsDir end
            local guid = ffi.new("CBRIRN_GUID", {
                0xFDD39AD0, 0x238F, 0x46AF,
                { 0xAD, 0xB4, 0x6C, 0x85, 0x48, 0x03, 0x69, 0xC7 }
            })
            local outPtr = ffi.new("void*[1]")
            local hr = w.shGet(guid, 0, nil, outPtr)
            if hr ~= 0 or outPtr[0] == nil then return nil end
            local res = w.fromWide(outPtr[0])
            w.coFree(outPtr[0])
            if type(res) == "string" and res ~= "" then
                w.docsDir = res
                return res
            end
            return nil
        end
        function w.attrOf(path)
            local wp = w.toWide(path)
            if not wp then return nil, 0 end
            local attr = tonumber(w.getAttr(wp))
            if attr == nil or attr == 0xFFFFFFFF then
                return nil, tonumber(w.getErr()) or 0
            end
            return attr, 0
        end
        function w.readFile(path)
            local wp = w.toWide(path)
            if not wp then return nil, 87 end
            -- GENERIC_READ, FILE_SHARE_READ|WRITE|DELETE, OPEN_EXISTING
            local h = w.createFile(wp, 0x80000000, 7, nil, 3, 0x80, nil)
            if not w.isValidHandle(h) then
                return nil, tonumber(w.getErr()) or 0
            end
            local chunks = {}
            local buf = ffi.new("uint8_t[65536]")
            local got = ffi.new("uint32_t[1]")
            local okRead = true
            while true do
                local rc = w.readFileRaw(h, buf, 65536, got, nil)
                if rc == 0 then
                    okRead = false
                    break
                end
                local n = tonumber(got[0]) or 0
                if n == 0 then break end
                chunks[#chunks + 1] = ffi.string(buf, n)
            end
            local err = okRead and 0 or (tonumber(w.getErr()) or 0)
            w.closeHandle(h)
            if not okRead then return nil, err end
            return table.concat(chunks), 0
        end
        function w.writeFile(path, content)
            local wp = w.toWide(path)
            if not wp then return false end
            local data = tostring(content or "")
            -- GENERIC_WRITE, share=0, CREATE_ALWAYS
            local h = w.createFile(wp, 0x40000000, 0, nil, 2, 0x80, nil)
            if not w.isValidHandle(h) then return false end
            local pos = 1
            local total = #data
            local wrote = ffi.new("uint32_t[1]")
            local okW = true
            while pos <= total do
                local chunk = data:sub(pos, pos + 65535)
                if w.writeFileRaw(h, chunk, #chunk, wrote, nil) == 0 or (tonumber(wrote[0]) or 0) == 0 then
                    okW = false
                    break
                end
                pos = pos + (tonumber(wrote[0]) or 0)
            end
            if okW then
                if w.flushBuffers(h) == 0 then okW = false end
            end
            w.closeHandle(h)
            if not okW then w.removeFile(path) end
            return okW
        end
        function w.createExclusive(path, content)
            local wp = w.toWide(path)
            if not wp then return "write_failed" end
            local data = tostring(content or "")
            -- GENERIC_WRITE, share=0, CREATE_NEW (1)
            local h = w.createFile(wp, 0x40000000, 0, nil, 1, 0x80, nil)
            if not w.isValidHandle(h) then
                local err = tonumber(w.getErr()) or 0
                if err == 80 or err == 183 then return "lock_busy" end
                return "write_failed"
            end
            local pos = 1
            local total = #data
            local wrote = ffi.new("uint32_t[1]")
            local okW = true
            while pos <= total do
                local chunk = data:sub(pos, pos + 65535)
                if w.writeFileRaw(h, chunk, #chunk, wrote, nil) == 0 or (tonumber(wrote[0]) or 0) == 0 then
                    okW = false
                    break
                end
                pos = pos + (tonumber(wrote[0]) or 0)
            end
            if okW then
                if w.flushBuffers(h) == 0 then okW = false end
            end
            w.closeHandle(h)
            if not okW then
                w.removeFile(path)
                return "write_failed"
            end
            return "ok"
        end
        function w.removeFile(path)
            local wp = w.toWide(path)
            if not wp then return false end
            return w.delFile(wp) ~= 0
        end
        function w.moveReplace(srcPath, dstPath, allowReplace)
            local ws = w.toWide(srcPath)
            local wd = w.toWide(dstPath)
            if not ws or not wd then return false end
            local flags = (allowReplace == false) and 0x8 or 0x9
            return w.moveEx(ws, wd, flags) ~= 0
        end
        function w.ensureDir(dirPath)
            local norm = tostring(dirPath or ""):gsub("/", "\\"):gsub("\\+$", "")
            if norm == "" then return false end
            local attr = w.attrOf(norm)
            if attr ~= nil then return (math.floor(attr / 16) % 2) == 1 end
            local prefix, rest
            if norm:sub(1, 2) == "\\\\" then
                local srv, shr, tail = norm:match("^\\\\([^\\]+)\\([^\\]+)\\?(.*)$")
                if not srv or not shr then return false end
                prefix = "\\\\" .. srv .. "\\" .. shr
                rest = tail or ""
            else
                local drv, tail = norm:match("^([A-Za-z]:)\\?(.*)$")
                if drv then prefix = drv; rest = tail or "" else prefix = ""; rest = norm end
            end
            local cur = prefix
            for seg in rest:gmatch("[^\\]+") do
                cur = (cur == "") and seg or (cur .. "\\" .. seg)
                local a = w.attrOf(cur)
                if a == nil then
                    local wc = w.toWide(cur)
                    if not wc then return false end
                    if w.mkDir(wc, nil) == 0 then
                        local err = tonumber(w.getErr()) or 0
                        local a2 = w.attrOf(cur)
                        if err ~= 183 or a2 == nil or (math.floor(a2 / 16) % 2) ~= 1 then
                            return false
                        end
                    end
                elseif (math.floor(a / 16) % 2) ~= 1 then
                    return false
                end
            end
            return true
        end
        function w.listDir(dirPath, dirsOnly)
            local pat = tostring(dirPath or ""):gsub("/", "\\"):gsub("\\+$", "") .. "\\*"
            local wp = w.toWide(pat)
            if not wp then return {}, false end
            local fd = ffi.new("CBRIRN_WIN32_FIND_DATAW")
            local h = w.findFirst(wp, fd)
            if not w.isValidHandle(h) then
                local err = tonumber(w.getErr()) or 0
                return {}, (err == 2 or err == 3)
            end
            local out = {}
            repeat
                local name = w.fromWide(fd.cFileName)
                if name and name ~= "." and name ~= ".." then
                    local attr = tonumber(fd.dwFileAttributes) or 0
                    local isDir = (math.floor(attr / 16) % 2) == 1
                    local isReparse = (math.floor(attr / 1024) % 2) == 1
                    if (not dirsOnly) or isDir then
                        out[#out + 1] = { name = name, isDir = isDir, isReparse = isReparse }
                    end
                end
            until w.findNext(h, fd) == 0
            local lastErr = tonumber(w.getErr()) or 0
            w.findClose(h)
            return out, (lastErr == 18 or lastErr == 0)
        end
        function w.copyDir(srcDir, dstDir)
            local srcAttr = w.attrOf(srcDir)
            if srcAttr == nil or (math.floor(srcAttr / 16) % 2) ~= 1 or (math.floor(srcAttr / 1024) % 2) == 1 then
                return false
            end
            if not w.ensureDir(dstDir) then return false end
            local entries, okList = w.listDir(srcDir, false)
            if not okList then return false end
            local sBase = tostring(srcDir):gsub("/", "\\"):gsub("\\+$", "")
            local dBase = tostring(dstDir):gsub("/", "\\"):gsub("\\+$", "")
            for _, ent in ipairs(entries) do
                if ent.isReparse then return false end
                local sPath = sBase .. "\\" .. ent.name
                local dPath = dBase .. "\\" .. ent.name
                if ent.isDir then
                    if not w.copyDir(sPath, dPath) then return false end
                else
                    local data, rErr = w.readFile(sPath)
                    if data == nil or rErr ~= 0 then return false end
                    if not w.writeFile(dPath, data) then return false end
                end
            end
            return true
        end
        function w.removeDir(dirPath)
            local norm = tostring(dirPath or ""):gsub("/", "\\"):gsub("\\+$", "")
            local attr, aErr = w.attrOf(norm)
            if attr == nil then
                return (aErr == 2 or aErr == 3)
            end
            if (math.floor(attr / 1024) % 2) == 1 then
                local wd = w.toWide(norm)
                return wd ~= nil and w.rmDir(wd) ~= 0
            end
            local entries, okList = w.listDir(norm, false)
            if not okList then return false end
            for _, ent in ipairs(entries) do
                local p = norm .. "\\" .. ent.name
                if ent.isDir then
                    if not w.removeDir(p) then return false end
                else
                    if not w.removeFile(p) then return false end
                end
            end
            local wd = w.toWide(norm)
            return wd ~= nil and w.rmDir(wd) ~= 0
        end
        function w.getFileMeta(path)
            local wp = w.toWide(path)
            if not wp then return nil end
            local info = ffi.new("CBRIRN_FILE_ATTR_DATA")
            if w.getAttrEx(wp, 0, info) == 0 then return nil end
            return string.format("%u:%u:%u:%u",
                tonumber(info.nFileSizeHigh) or 0,
                tonumber(info.nFileSizeLow) or 0,
                tonumber(info.ftLastWriteTime[1]) or 0,
                tonumber(info.ftLastWriteTime[0]) or 0),
                (tonumber(info.ftLastWriteTime[1]) or 0) * 4294967296 + (tonumber(info.ftLastWriteTime[0]) or 0)
        end
        return w
    end)
    if okInit and type(api) == "table" then
        _G._CBRIRN_WIN32_FFI = api
        return api
    end
    _G._CBRIRN_WIN32_FFI = false
    return nil
end

function CBRIRN.GetDocumentsDir()
    if type(CBRIRN._docsDirOverride) == "string" and CBRIRN._docsDirOverride ~= "" then
        return CBRIRN._docsDirOverride
    end
    local w = _getWin32()
    if w then
        local ok, resolved = pcall(w.getDocsDir)
        if ok and type(resolved) == "string" and resolved ~= "" then
            return resolved
        end
    end
    if type(os) == "table" and type(os.getenv) == "function" then
        local up = os.getenv("USERPROFILE")
        if up and up ~= "" then return up .. "\\Documents" end
        local home = os.getenv("HOME")
        if home and home ~= "" then return home .. "/Documents" end
    end
    return nil
end

function CBRIRN.GetProfileRoot()
    if type(CBRIRN._profileRootOverride) == "string" and CBRIRN._profileRootOverride ~= "" then
        return CBRIRN._profileRootOverride
    end
    local docs = CBRIRN.GetDocumentsDir()
    if not docs or docs == "" then return nil end
    local sep = _sep(docs)
    return docs .. sep .. CBRIRN.DetectEngineName()
end

function CBRIRN._ensureDir(dirPath)
    if not dirPath or dirPath == "" then return false end
    if type(CBRIRN._mkdirOverride) == "function" then
        return CBRIRN._mkdirOverride(dirPath) == true
    end
    if _isWindowsPath(dirPath) then
        local w = _getWin32()
        if w then
            local ok, res = pcall(w.ensureDir, dirPath)
            if ok then return res == true end
        end
    end
    if type(os) ~= "table" or type(os.execute) ~= "function" then return false end
    if _isWindowsPath(dirPath) then
        local p = dirPath:gsub("/", "\\")
        local ok, code = pcall(os.execute, 'cmd /d /s /c "if not exist ' .. _winQuote(p) .. ' mkdir ' .. _winQuote(p) .. ' >nul 2>nul"')
        return ok and (code == true or code == 0)
    end
    local ok, code = pcall(os.execute, 'mkdir -p "' .. dirPath:gsub('"', '\\"') .. '" >/dev/null 2>&1')
    return ok and (code == true or code == 0)
end

local function _removeDir(dirPath)
    if not dirPath or dirPath == "" then return false end
    if type(CBRIRN._removeDirOverride) == "function" then
        return CBRIRN._removeDirOverride(dirPath) == true
    end
    if _isWindowsPath(dirPath) then
        local w = _getWin32()
        if w then
            local ok, res = pcall(w.removeDir, dirPath)
            if ok then return res == true end
        end
    end
    if type(os) ~= "table" or type(os.execute) ~= "function" then return false end
    if _isWindowsPath(dirPath) then
        local p = dirPath:gsub("/", "\\")
        local ok, code = pcall(os.execute, 'cmd /d /s /c "if exist ' .. _winQuote(p) .. ' rmdir /s /q ' .. _winQuote(p) .. ' >nul 2>nul"')
        return ok and (code == true or code == 0)
    end
    local ok, code = pcall(os.execute, 'rm -rf "' .. dirPath:gsub('"', '\\"') .. '" >/dev/null 2>&1')
    return ok and (code == true or code == 0)
end

local function _moveDir(srcDir, dstDir)
    if not srcDir or not dstDir or srcDir == "" or dstDir == "" then return false end
    if type(CBRIRN._moveDirOverride) == "function" then
        return CBRIRN._moveDirOverride(srcDir, dstDir) == true
    end
    if _isWindowsPath(srcDir) then
        local w = _getWin32()
        if w then
            local ok, res = pcall(w.moveReplace, srcDir, dstDir, false)
            if ok then return res == true end
        end
    end
    if type(os) == "table" and type(os.rename) == "function" then
        local okR = os.rename(srcDir, dstDir)
        if okR then return true end
    end
    if type(os) ~= "table" or type(os.execute) ~= "function" then return false end
    if _isWindowsPath(srcDir) then
        local s = srcDir:gsub("/", "\\")
        local d = dstDir:gsub("/", "\\")
        local ok, code = pcall(os.execute, 'cmd /d /s /c "move /Y ' .. _winQuote(s) .. ' ' .. _winQuote(d) .. ' >nul 2>nul"')
        return ok and (code == true or code == 0)
    end
    local ok, code = pcall(os.execute, 'mv "' .. srcDir .. '" "' .. dstDir .. '" >/dev/null 2>&1')
    return ok and (code == true or code == 0)
end

function CBRIRN._copyDir(srcDir, dstDir)
    if not srcDir or not dstDir or srcDir == "" or dstDir == "" then return false end
    if type(CBRIRN._copyDirOverride) == "function" then
        return CBRIRN._copyDirOverride(srcDir, dstDir) == true
    end
    if _isWindowsPath(srcDir) then
        local w = _getWin32()
        if w then
            local ok, res = pcall(w.copyDir, srcDir, dstDir)
            if ok then return res == true end
        end
    end
    if type(os) ~= "table" or type(os.execute) ~= "function" then return false end
    if _isWindowsPath(srcDir) then
        local s = srcDir:gsub("/", "\\")
        local d = dstDir:gsub("/", "\\")
        -- Copy into destination without /MIR; /R:0 /W:0 prevents stalling the game thread on locked files (R19).
        local ok, code = pcall(os.execute,
            'cmd /d /s /c "if exist ' .. _winQuote(s) .. ' (robocopy ' .. _winQuote(s) .. ' ' .. _winQuote(d) .. ' /E /COPY:DAT /R:0 /W:0 /NFL /NDL /NJH /NJS /NP >nul 2>nul & if errorlevel 8 (exit /b 1) else (exit /b 0)) else (exit /b 1)"')
        return ok and (code == true or code == 0)
    end
    local ok, code = pcall(os.execute,
        'test -d "' .. srcDir .. '" && mkdir -p "' .. dstDir .. '" && cp -a "' .. srcDir .. '/." "' .. dstDir .. '/"')
    return ok and (code == true or code == 0)
end

-- Stage a replacement in a run-isolated temp folder and swap only after copy succeeds.
-- If staging or swap fails, the previous committed backup remains untouched.
function CBRIRN._copyDirStaged(srcDir, dstDir)
    if not srcDir or not dstDir or srcDir == "" or dstDir == "" then return false end
    if type(CBRIRN._copyDirOverride) == "function" then
        return CBRIRN._copyDirOverride(srcDir, dstDir) == true
    end
    local opTag = _sessionTag()
    local staging = dstDir .. "." .. opTag .. ".staging"
    local old = dstDir .. "." .. opTag .. ".old"
    _removeDir(staging)
    if not CBRIRN._ensureDir(staging) then return false end
    if not CBRIRN._copyDir(srcDir, staging) then
        _removeDir(staging)
        return false
    end
    local hadOld = CBRIRN._dirExists(dstDir)
    if hadOld then
        _removeDir(old)
        if not _moveDir(dstDir, old) then
            _removeDir(staging)
            return false
        end
    end
    if not _moveDir(staging, dstDir) then
        if hadOld then _moveDir(old, dstDir) end
        _removeDir(staging)
        return false
    end
    if hadOld then _removeDir(old) end
    return true
end

local function _hasWindowsFfi()
    return _getWin32() ~= nil
end

function CBRIRN.IsStorageAvailable()
    local root = CBRIRN.GetProfileRoot()
    if not root or root == "" then return false end
    local hasClock = (type(CBRIRN._clockOverride) == "function")
        or (type(os) == "table" and type(os.time) == "function")
    local hasRWOverride = (type(CBRIRN._writeOverride) == "function"
        and (type(CBRIRN._readOverride) == "function" or type(CBRIRN._fileExistsOverride) == "function"))
    local hasRW = hasRWOverride
        or (_isWindowsPath(root) and _hasWindowsFfi())
        or (type(io) == "table" and type(io.open) == "function")
    local hasDir = (type(CBRIRN._mkdirOverride) == "function" and type(CBRIRN._copyDirOverride) == "function")
        or (_isWindowsPath(root) and _hasWindowsFfi())
        or (type(os) == "table" and type(os.execute) == "function")
    if _isWindowsPath(root) and not _hasWindowsFfi() and not hasRWOverride then
        return false
    end
    return hasClock and hasRW and hasDir
end

local function _readU32LE(s, pos1)
    local b1, b2, b3, b4 = string.byte(s, pos1, pos1 + 3)
    if not b4 then return nil end
    return b1 + b2 * 256 + b3 * 65536 + b4 * 16777216
end

-- Structural BALDUR.GAM validation (R04): verifies mandatory sections, party NPC structs,
-- embedded CRE V1.0 records, non-party NPC structs, globals, journal, and V2.x locations.
function CBRIRN._validateGamBytes(data)
    if type(data) ~= "string" or #data < 0xb4 then return false end
    local len = #data
    local sig = data:sub(1, 8)
    if sig ~= "GAMEV2.0" and sig ~= "GAMEV2.1" and sig ~= "GAMEV1.1" then
        return false
    end
    local function checkSection(offPos1, cntPos1, elemSize, requiredMin, requiredMax)
        local off = _readU32LE(data, offPos1)
        local cnt = _readU32LE(data, cntPos1)
        if off == nil or cnt == nil then return nil, nil end
        if requiredMin and cnt < requiredMin then return nil, nil end
        if requiredMax and cnt > requiredMax then return nil, nil end
        if cnt > 0 then
            if off < 0xb4 or off > len or cnt > math.floor((len - off) / elemSize) then
                return nil, nil
            end
        end
        return off, cnt
    end
    local partyOff, partyCnt = checkSection(0x21, 0x25, 0x160, 1, 16)
    if partyOff == nil then return false end
    for i = 0, partyCnt - 1 do
        local rec = partyOff + i * 0x160
        local creOff = _readU32LE(data, rec + 0x05)
        local creSize = _readU32LE(data, rec + 0x09)
        if creOff == nil or creSize == nil or creSize < 0x2d4 or creOff < 0xb4 or creOff > len or creSize > (len - creOff) then
            return false
        end
        if data:sub(creOff + 1, creOff + 8) ~= "CRE V1.0" then
            return false
        end
    end
    local npOff, npCnt = checkSection(0x31, 0x35, 0x160, 0, nil)
    if npOff == nil then return false end
    for i = 0, npCnt - 1 do
        local rec = npOff + i * 0x160
        local creOff = _readU32LE(data, rec + 0x05)
        local creSize = _readU32LE(data, rec + 0x09)
        if creOff == nil or creSize == nil then return false end
        if creSize > 0 then
            if creSize < 0x2d4 or creOff < 0xb4 or creOff > len or creSize > (len - creOff) then
                return false
            end
            if data:sub(creOff + 1, creOff + 8) ~= "CRE V1.0" then
                return false
            end
        end
    end
    if checkSection(0x39, 0x3d, 84, 0, nil) == nil then return false end
    -- GAM V1.1/V2.x journal offset is 0x50 (Lua 0x51), journal count is 0x4c (Lua 0x4d).
    if checkSection(0x51, 0x4d, 12, 0, nil) == nil then return false end
    if sig == "GAMEV2.0" or sig == "GAMEV2.1" then
        if checkSection(0x6d, 0x71, 12, 0, nil) == nil then return false end
        if checkSection(0x79, 0x7d, 12, 0, nil) == nil then return false end
    end
    return true
end

local _ZLIB_POW2 = {
    [0] = 1, 2, 4, 8, 16, 32, 64, 128, 256, 512,
    1024, 2048, 4096, 8192, 16384, 32768, 65536,
}
local _ZLIB_CL_ORDER = { 16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15 }
local _ZLIB_LEN_BASE = {
    3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15, 17, 19, 23, 27, 31,
    35, 43, 51, 59, 67, 83, 99, 115, 131, 163, 195, 227, 258,
}
local _ZLIB_LEN_EXTRA = {
    0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2,
    3, 3, 3, 3, 4, 4, 4, 4, 5, 5, 5, 5, 0,
}
local _ZLIB_DIST_BASE = {
    1, 2, 3, 4, 5, 7, 9, 13, 17, 25, 33, 49, 65, 97, 129, 193,
    257, 385, 513, 769, 1025, 1537, 2049, 3073, 4097, 6145, 8193, 12289, 16385, 24577,
}
local _ZLIB_DIST_EXTRA = {
    0, 0, 0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6,
    7, 7, 8, 8, 9, 9, 10, 10, 11, 11, 12, 12, 13, 13,
}

local function _buildHuffTree(lengths, numSyms, treeType)
    local counts = {}
    for b = 0, 15 do counts[b] = 0 end
    local maxLen = 0
    for i = 0, numSyms - 1 do
        local l = lengths[i] or 0
        if l < 0 or l > 15 then return nil end
        counts[l] = counts[l] + 1
        if l > maxLen then maxLen = l end
    end
    local left = 1
    for b = 1, 15 do
        left = left * 2 - counts[b]
        if left < 0 then return nil end
    end
    -- Match RFC 1951 §3.2.7 and zlib inftrees.c:115-123 exactly:
    -- code-length trees must be complete; lit/len trees allow left>0 only for single length-1 code;
    -- distance trees allow empty (maxLen==0) or single length-1 code (maxLen==1).
    if left > 0 then
        if treeType == "codes" then
            return nil
        elseif treeType == "lens" then
            if maxLen ~= 1 then return nil end
        elseif treeType == "dists" then
            if maxLen > 1 then return nil end
        else
            return nil
        end
    end
    local offs = { [1] = 0 }
    for b = 1, 14 do
        offs[b + 1] = offs[b] + counts[b]
    end
    local syms = {}
    for i = 0, numSyms - 1 do
        local l = lengths[i] or 0
        if l > 0 then
            offs[l] = offs[l] + 1
            syms[offs[l]] = i
        end
    end
    return { counts = counts, syms = syms }
end

local _FIXED_LIT_TREE, _FIXED_DIST_TREE
do
    local ll = {}
    for i = 0, 143 do ll[i] = 8 end
    for i = 144, 255 do ll[i] = 9 end
    for i = 256, 279 do ll[i] = 7 end
    for i = 280, 287 do ll[i] = 8 end
    _FIXED_LIT_TREE = _buildHuffTree(ll, 288, "lens")
    local dl = {}
    for i = 0, 31 do dl[i] = 5 end
    _FIXED_DIST_TREE = _buildHuffTree(dl, 32, "dists")
end

local function _verifyZlibEntry(data, zStart, cmpLen, expectedUncLen)
    if cmpLen < 7 or expectedUncLen < 0 or expectedUncLen > 67108864 then return false end
    local zLast = zStart + cmpLen - 1
    if zLast > #data then return false end
    local cmf, flg = string.byte(data, zStart, zStart + 1)
    if (cmf % 16) ~= 8 then return false end
    local cinfo = math.floor(cmf / 16)
    if cinfo > 7 then return false end
    if (math.floor(flg / 32) % 2) ~= 0 then return false end
    if ((cmf * 256 + flg) % 31) ~= 0 then return false end
    local maxWindow = _ZLIB_POW2[cinfo + 8]
    local pos = zStart + 2
    local zEnd = zLast - 4
    local bitBuf = 0
    local bitCnt = 0
    local byteFn = string.byte

    local function readBits(n)
        if n == 0 then return 0 end
        while bitCnt < n do
            if pos > zEnd then return nil end
            bitBuf = bitBuf + byteFn(data, pos) * _ZLIB_POW2[bitCnt]
            pos = pos + 1
            bitCnt = bitCnt + 8
        end
        local m = _ZLIB_POW2[n]
        local v = bitBuf % m
        bitBuf = (bitBuf - v) / m
        bitCnt = bitCnt - n
        return v
    end

    local function readAlignedByte()
        if bitCnt >= 8 then
            local v = bitBuf % 256
            bitBuf = (bitBuf - v) / 256
            bitCnt = bitCnt - 8
            return v
        end
        if pos > zEnd then return nil end
        local v = byteFn(data, pos)
        pos = pos + 1
        return v
    end

    local function decodeSym(tree)
        local counts = tree.counts
        local syms = tree.syms
        local code = 0
        local first = 0
        local idx = 0
        for b = 1, 15 do
            if bitCnt == 0 then
                if pos > zEnd then return nil end
                bitBuf = byteFn(data, pos)
                pos = pos + 1
                bitCnt = 8
            end
            local bitVal = bitBuf % 2
            bitBuf = (bitBuf - bitVal) / 2
            bitCnt = bitCnt - 1
            code = code * 2 + bitVal
            local c = counts[b]
            if code < first + c then
                return syms[idx + (code - first) + 1]
            end
            idx = idx + c
            first = (first + c) * 2
        end
        return nil
    end

    -- Bounded circular sliding window (<= 32 KiB) so large SAV entries never allocate multi-MiB Lua tables (R25).
    local ring = {}
    local winMask = maxWindow
    local outLen = 0
    local s1 = 1
    local s2 = 0
    local adlerN = 0
    local bfinal = 0
    while bfinal == 0 do
        local bf = readBits(1)
        local btype = readBits(2)
        if bf == nil or btype == nil or btype == 3 then return false end
        bfinal = bf
        if btype == 0 then
            local rem = bitCnt % 8
            if rem > 0 then
                local m = _ZLIB_POW2[rem]
                bitBuf = (bitBuf - (bitBuf % m)) / m
                bitCnt = bitCnt - rem
            end
            local l0 = readAlignedByte()
            local l1 = readAlignedByte()
            local nl0 = readAlignedByte()
            local nl1 = readAlignedByte()
            if not nl1 then return false end
            if (l0 + nl0) ~= 255 or (l1 + nl1) ~= 255 then return false end
            local blen = l0 + l1 * 256
            if outLen + blen > expectedUncLen then return false end
            for _ = 1, blen do
                local bv = readAlignedByte()
                if not bv then return false end
                ring[(outLen % winMask) + 1] = bv
                outLen = outLen + 1
                s1 = s1 + bv
                s2 = s2 + s1
                adlerN = adlerN + 1
                if adlerN >= 5552 then
                    s1 = s1 % 65521
                    s2 = s2 % 65521
                    adlerN = 0
                end
            end
        else
            local litTree, distTree
            if btype == 1 then
                litTree = _FIXED_LIT_TREE
                distTree = _FIXED_DIST_TREE
            else
                local hlitRaw = readBits(5)
                local hdistRaw = readBits(5)
                local hclenRaw = readBits(4)
                if hlitRaw == nil or hdistRaw == nil or hclenRaw == nil then return false end
                local hlit = hlitRaw + 257
                local hdist = hdistRaw + 1
                local hclen = hclenRaw + 4
                if hlit > 286 or hdist > 30 then return false end
                local clLens = {}
                for i = 0, 18 do clLens[i] = 0 end
                for i = 1, hclen do
                    local v = readBits(3)
                    if not v then return false end
                    clLens[_ZLIB_CL_ORDER[i]] = v
                end
                local clTree = _buildHuffTree(clLens, 19, "codes")
                if not clTree then return false end
                local total = hlit + hdist
                local allLens = {}
                local k = 0
                while k < total do
                    local sym = decodeSym(clTree)
                    if not sym then return false end
                    if sym < 16 then
                        allLens[k] = sym
                        k = k + 1
                    else
                        local repVal, repCnt
                        if sym == 16 then
                            if k == 0 then return false end
                            local ex = readBits(2)
                            if not ex then return false end
                            repVal = allLens[k - 1]
                            repCnt = 3 + ex
                        elseif sym == 17 then
                            local ex = readBits(3)
                            if not ex then return false end
                            repVal = 0
                            repCnt = 3 + ex
                        elseif sym == 18 then
                            local ex = readBits(7)
                            if not ex then return false end
                            repVal = 0
                            repCnt = 11 + ex
                        else
                            return false
                        end
                        if k + repCnt > total then return false end
                        for _ = 1, repCnt do
                            allLens[k] = repVal
                            k = k + 1
                        end
                    end
                end
                local litLens = {}
                for i = 0, hlit - 1 do litLens[i] = allLens[i] end
                if (litLens[256] or 0) == 0 then return false end
                local distLens = {}
                for i = 0, hdist - 1 do distLens[i] = allLens[hlit + i] end
                litTree = _buildHuffTree(litLens, hlit, "lens")
                distTree = _buildHuffTree(distLens, hdist, "dists")
                if not litTree or not distTree then return false end
            end
            while true do
                local sym = decodeSym(litTree)
                if sym == nil then return false end
                if sym < 256 then
                    if outLen >= expectedUncLen then return false end
                    ring[(outLen % winMask) + 1] = sym
                    outLen = outLen + 1
                    s1 = s1 + sym
                    s2 = s2 + s1
                    adlerN = adlerN + 1
                    if adlerN >= 5552 then
                        s1 = s1 % 65521
                        s2 = s2 % 65521
                        adlerN = 0
                    end
                elseif sym == 256 then
                    break
                else
                    if sym > 285 then return false end
                    local lIdx = sym - 256
                    local lEx = readBits(_ZLIB_LEN_EXTRA[lIdx])
                    if not lEx then return false end
                    local copyLen = _ZLIB_LEN_BASE[lIdx] + lEx
                    local dSym = decodeSym(distTree)
                    if dSym == nil or dSym > 29 then return false end
                    local dEx = readBits(_ZLIB_DIST_EXTRA[dSym + 1])
                    if not dEx then return false end
                    local dist = _ZLIB_DIST_BASE[dSym + 1] + dEx
                    if dist > outLen or dist > maxWindow then return false end
                    if outLen + copyLen > expectedUncLen then return false end
                    for _ = 1, copyLen do
                        local bv = ring[((outLen - dist) % winMask) + 1]
                        ring[(outLen % winMask) + 1] = bv
                        outLen = outLen + 1
                        s1 = s1 + bv
                        s2 = s2 + s1
                        adlerN = adlerN + 1
                        if adlerN >= 5552 then
                            s1 = s1 % 65521
                            s2 = s2 % 65521
                            adlerN = 0
                        end
                    end
                end
            end
        end
    end
    if bitCnt >= 8 or pos ~= (zEnd + 1) then return false end
    if outLen ~= expectedUncLen then return false end
    s1 = s1 % 65521
    s2 = s2 % 65521
    local a1, a2, a3, a4 = byteFn(data, zEnd + 1, zLast)
    return (a1 * 256 + a2) == s2 and (a3 * 256 + a4) == s1
end

function CBRIRN._validateSavBytes(data)
    if type(data) ~= "string" or #data <= 8 then return false end
    if data:sub(1, 8) ~= "SAV V1.0" then return false end
    local len = #data
    local pos = 9
    local entries = 0
    while pos <= len do
        if pos + 3 > len then return false end
        local fnLen = _readU32LE(data, pos)
        if not fnLen or fnLen < 2 or fnLen > 260 then return false end
        pos = pos + 4
        if pos + fnLen + 8 - 1 > len then return false end
        if string.byte(data, pos + fnLen - 1) ~= 0 then return false end
        local fnStr = data:sub(pos, pos + fnLen - 2)
        if fnStr == "." or fnStr == ".." then return false end
        local lastCh = string.byte(fnStr, #fnStr)
        if lastCh == 32 or lastCh == 46 then return false end
        for i = 1, #fnStr do
            local ch = string.byte(fnStr, i)
            if not ch or ch < 32 or ch == 127
                or ch == 47 or ch == 92 or ch == 58
                or ch == 42 or ch == 63 or ch == 34
                or ch == 60 or ch == 62 or ch == 124 then
                return false
            end
        end
        local baseUpper = (fnStr:match("^([^%.]+)") or fnStr):upper()
        if baseUpper == "CON" or baseUpper == "CONIN$" or baseUpper == "CONOUT$"
            or baseUpper == "PRN" or baseUpper == "AUX" or baseUpper == "NUL"
            or baseUpper:match("^COM[1-9\178\179\185]$") or baseUpper:match("^LPT[1-9\178\179\185]$")
            or baseUpper:match("^COM\194[\178\179\185]$") or baseUpper:match("^LPT\194[\178\179\185]$") then
            return false
        end
        pos = pos + fnLen
        local uncLen = _readU32LE(data, pos)
        local cmpLen = _readU32LE(data, pos + 4)
        if uncLen == nil or cmpLen == nil then return false end
        pos = pos + 8
        if cmpLen < 7 or pos + cmpLen - 1 > len then return false end
        if not _verifyZlibEntry(data, pos, cmpLen, uncLen) then
            return false
        end
        pos = pos + cmpLen
        entries = entries + 1
    end
    return entries >= 1 and pos == (len + 1)
end

local function _checkPathMissing(path)
    if not path or path == "" then return false end
    if type(CBRIRN._fileExistsOverride) == "function" then
        return CBRIRN._fileExistsOverride(path) ~= true
    end
    if type(CBRIRN._readOverride) == "function" then
        return CBRIRN._readOverride(path) == nil
    end
    local w = _getWin32()
    if w and _isWindowsPath(path) then
        local okAttr, attr, err = pcall(w.attrOf, path)
        if okAttr then
            return attr == nil and (err == 2 or err == 3)
        end
        return false
    end
    -- Without Win32 error codes we cannot safely distinguish ENOENT from EACCES/IO error.
    return false
end

local function _winPathExistsPositive(path)
    if not path or path == "" then return false end
    local w = _getWin32()
    if w and _isWindowsPath(path) then
        local okAttr, attr = pcall(w.attrOf, path)
        return okAttr and attr ~= nil
    end
    return false
end

function CBRIRN._fileExists(path)
    if not path or path == "" then return false end
    if type(CBRIRN._fileExistsOverride) == "function" then
        return CBRIRN._fileExistsOverride(path) == true
    end
    if type(CBRIRN._readOverride) ~= "function" and _isWindowsPath(path) then
        local w = _getWin32()
        if w then
            local okAttr, attr = pcall(w.attrOf, path)
            if okAttr then return attr ~= nil end
        end
    end
    if type(io) == "table" and type(io.open) == "function" then
        local f = io.open(path, "rb")
        if f then f:close() return true end
    end
    if type(CBRIRN._readOverride) == "function" then
        return CBRIRN._readOverride(path) ~= nil
    end
    return false
end

local function _removeFile(path)
    if not path or path == "" then return false end
    if type(CBRIRN._removeFileOverride) == "function" then
        local ok, res = pcall(CBRIRN._removeFileOverride, path)
        return ok and res ~= false
    end
    if type(CBRIRN._writeOverride) ~= "function" and _isWindowsPath(path) then
        local w = _getWin32()
        if w then
            local ok, res = pcall(w.removeFile, path)
            return ok and res == true
        end
    end
    if type(os) == "table" and type(os.remove) == "function" then
        local ok, res = pcall(os.remove, path)
        return ok and res ~= nil
    end
    return false
end
CBRIRN.RemoveFile = _removeFile

local function _hasIncompleteRestoreMarker(dirPath)
    if not dirPath or dirPath == "" then return false end
    local mp = dirPath .. _sep(dirPath) .. ".inprog_restore"
    if CBRIRN.ReadFile(mp) ~= nil then return true end
    if type(CBRIRN._writeOverride) ~= "function" and CBRIRN._fileExists(mp) then
        return true
    end
    return false
end

local _readGamBytes
local _readSavBytes
local _hasCleanExpectedToken
local _dirState
local _normalizeCombatSessions

function CBRIRN._dirExists(dirPath)
    if not dirPath or dirPath == "" then return false end
    if _hasIncompleteRestoreMarker(dirPath) then return false end
    if type(CBRIRN._dirExistsOverride) == "function" then
        return CBRIRN._dirExistsOverride(dirPath) == true
    end
    local gamData, gOk = _readGamBytes(dirPath)
    if not gOk or gamData == nil or not CBRIRN._validateGamBytes(gamData) then return false end
    local savData, sOk = _readSavBytes(dirPath)
    if not sOk or savData == nil then return false end
    return CBRIRN._validateSavBytes(savData)
end

local function _winReplaceAtomic(tmpPath, dstPath, allowReplace)
    local w = _getWin32()
    if not w then return false end
    local ok, res = pcall(w.moveReplace, tmpPath, dstPath, allowReplace)
    return ok and res == true
end

local _verifyRunLockHeld

-- Atomic replacement that preserves the previous generation on any failure.
-- Never removes destination before rename and never falls back to direct truncation.
function CBRIRN.WriteFileAtomic(path, content, allowReplace, expectedPrevRaw)
    if not path or path == "" then return false end
    local replace = (allowReplace ~= false)
    if not replace then
        if type(CBRIRN._fileExistsOverride) == "function" and CBRIRN._fileExistsOverride(path) == true then
            return false, "cas_conflict"
        end
        if type(CBRIRN._writeOverride) == "function" and CBRIRN.ReadFile(path) ~= nil then
            return false, "cas_conflict"
        end
    end
    local function _casOk()
        if expectedPrevRaw == nil then return true end
        local curRaw = CBRIRN.ReadFile(path)
        if expectedPrevRaw == false then
            if curRaw ~= nil then return false end
            if type(CBRIRN._writeOverride) ~= "function" and not _checkPathMissing(path) then
                return false
            end
            return true
        end
        return curRaw == expectedPrevRaw
    end
    local function _lockOkIfHeld()
        local lk = CBRIRN._state and CBRIRN._state._activeRunLock
        if expectedPrevRaw ~= nil and type(lk) == "table" and lk.path ~= path then
            if type(_verifyRunLockHeld) == "function" then
                return _verifyRunLockHeld(lk.runId)
            end
            return CBRIRN.ReadFile(lk.path) == lk.payload
        end
        return true
    end
    if type(CBRIRN._writeOverride) == "function" then
        if not _lockOkIfHeld() or not _casOk() or not _lockOkIfHeld() then return false, "cas_conflict" end
        return CBRIRN._writeOverride(path, content) == true
    end
    local w = _isWindowsPath(path) and _getWin32() or nil
    local tmp = path .. "." .. _sessionTag() .. ".tmp"
    if w then
        if not w.writeFile(tmp, content) then
            pcall(w.removeFile, tmp)
            return false
        end
    else
        if type(io) ~= "table" or type(io.open) ~= "function" then return false end
        local f = io.open(tmp, "wb")
        if not f then return false end
        local okW = f:write(tostring(content or ""))
        local okC = f:close()
        if not okW or okC == nil or okC == false then
            if type(os) == "table" and type(os.remove) == "function" then
                pcall(os.remove, tmp)
            end
            return false
        end
    end
    if not _lockOkIfHeld() or not _casOk() or not _lockOkIfHeld() then
        _removeFile(tmp)
        return false, "cas_conflict"
    end
    local moved = false
    if _isWindowsPath(path) then
        moved = _winReplaceAtomic(tmp, path, replace)
    elseif type(os) == "table" and type(os.rename) == "function" then
        if not replace then
            local probe = io.open(path, "rb")
            if probe then probe:close() _removeFile(tmp) return false, "cas_conflict" end
        end
        local okR = os.rename(tmp, path)
        moved = okR == true
    end
    if not moved then
        _removeFile(tmp)
        if not replace and not _checkPathMissing(path) then
            return false, "cas_conflict"
        end
        return false
    end
    return true
end

function CBRIRN.ReadFileChecked(path)
    if not path or path == "" then return nil, "read_error" end
    if type(CBRIRN._readOverride) == "function" then
        local d = CBRIRN._readOverride(path)
        if type(d) == "string" then return d, "ok" end
        if _checkPathMissing(path) then return nil, "missing" end
        return nil, "read_error"
    end
    if _isWindowsPath(path) then
        local w = _getWin32()
        if w then
            local data, err = w.readFile(path)
            if type(data) == "string" then return data, "ok" end
            if err == 2 or err == 3 then return nil, "missing" end
            return nil, "read_error"
        end
    end
    if type(io) ~= "table" or type(io.open) ~= "function" then return nil, "read_error" end
    local f = io.open(path, "rb")
    if not f then
        if _checkPathMissing(path) then return nil, "missing" end
        return nil, "read_error"
    end
    local data = _readExactOpenFile(f)
    if type(data) ~= "string" then return nil, "read_error" end
    return data, "ok"
end

function CBRIRN.ReadFile(path)
    local data, st = CBRIRN.ReadFileChecked(path)
    if st == "ok" then return data end
    return nil
end

CBRIRN._state = CBRIRN._state or {
    journal = nil,
    journalQuarantined = false,
    quarantineRunId = nil,
    lastQuarantineCheckTick = nil,
    lastQuarantineCheckEpoch = nil,
    hadCommittedJournal = {},
    storageWritable = nil,
    saveSlotUnreadable = false,
    lastWriteProbeTick = nil,
    lastWriteProbeEpoch = nil,
    persistedDirtyCombat = nil,
    lastDirtyRetryTick = nil,
    lastDirtyRetryEpoch = nil,
    tokenNonce = 0,
    lastPollTick = nil,
    lastIntervalEpoch = 0,
    lastArea = nil,
    lastChapter = nil,
    deathRecorded = false,
    loadedCheckedForRun = nil,
    inCombat = false,
    ownCombatDirty = false,
    saveGuardWrapped = false,
    wrappedGuards = {},
    pendingCheckpoint = nil,
    pendingQuit = nil,
    unsavedQuitConfirm = nil,
    foreignCombatWatch = {},
    lastLeaseCheckEpoch = 0,
    staleSessionFenced = false,
    fencedAtJournalSeq = nil,
    _inInternalQuickSave = false,
    _inInternalSave = false,
    _inInternalQuit = false,
    retryBackoffUntil = 0,
    retryBackoffEpoch = nil,
    retryBackoffTick = nil,
    lastJournalWriteFailTick = nil,
    lastJournalWriteFailEpoch = nil,
    quarantineDeltas = {},
}

CBRIRN._quarantineDeltas = CBRIRN._quarantineDeltas or {}
CBRIRN._batchSeq = CBRIRN._batchSeq or 0

function CBRIRN.ResetSession(profileOverride)
    local st = CBRIRN._state
    st.pendingQuit = nil
    st.unsavedQuitConfirm = nil
    st.foreignCombatWatch = {}
    st.lastLeaseCheckEpoch = 0
    st.staleSessionFenced = false
    st.fencedAtJournalSeq = nil
    st.authorizedJournalSeq = nil
    st.authorizedJournalToken = nil
    st._inInternalQuickSave = false
    st._inInternalSave = false
    st._inInternalQuit = false
    if st.pendingCheckpoint ~= nil then
        local chm = _G.CBRCHM
        local prof = profileOverride or ((type(chm) == "table" and type(chm._state) == "table") and chm._state.profile or nil)
        if type(prof) == "table" and prof.runId == st.pendingCheckpoint.runId then
            pcall(CBRIRN._pollPendingCheckpoint, prof, true)
        end
    end
    st.journal = nil
    st.journalQuarantined = false
    st.quarantineRunId = nil
    st.lastQuarantineCheckTick = nil
    st.lastQuarantineCheckEpoch = nil
    st.storageWritable = nil
    st.saveSlotUnreadable = false
    st.lastWriteProbeTick = nil
    st.lastWriteProbeEpoch = nil
    st.persistedDirtyCombat = nil
    st.lastDirtyRetryTick = nil
    st.lastDirtyRetryEpoch = nil
    st.lastPollTick = nil
    st.lastIntervalEpoch = 0
    st.lastArea = nil
    st.lastChapter = nil
    st.checkedChapterDir = nil
    st.deathRecorded = false
    st.loadedCheckedForRun = nil
    st.inCombat = false
    st.ownCombatDirty = false
    st.pendingCheckpoint = nil
    st.retryBackoffUntil = 0
    st.retryBackoffEpoch = nil
    st.retryBackoffTick = nil
    st.lastJournalWriteFailTick = nil
    st.lastJournalWriteFailEpoch = nil
    st.loadPenaltyEvaluatedForProfile = nil
end

local function _markJournalWriteFailed()
    local st = CBRIRN._state
    st.lastJournalWriteFailEpoch = _nowEpoch()
    local curTick = (type(_G.CBRCHM) == "table" and type(_G.CBRCHM._getWorldTick) == "function")
        and _G.CBRCHM._getWorldTick() or nil
    st.lastJournalWriteFailTick = (type(curTick) == "number") and curTick or nil
end

local function _isJournalWriteBackedOff()
    local st = CBRIRN._state
    local fEp = st.lastJournalWriteFailEpoch
    local fTk = st.lastJournalWriteFailTick
    if fEp == nil and fTk == nil then return false end
    local nowEp = _nowEpoch()
    if fEp ~= nil and (nowEp - fEp) >= 5 then return false end
    local curTick = (type(_G.CBRCHM) == "table" and type(_G.CBRCHM._getWorldTick) == "function")
        and _G.CBRCHM._getWorldTick() or nil
    if fTk ~= nil and type(curTick) == "number" and (curTick - fTk) >= 75 then return false end
    return true
end

local function _enterQuarantine(runId)
    local st = CBRIRN._state
    st.journal = nil
    st.journalQuarantined = true
    st.quarantineRunId = runId
    st.loadedCheckedForRun = nil
    st.lastQuarantineCheckEpoch = _nowEpoch()
    st.lastQuarantineCheckTick = (type(_G.CBRCHM) == "table" and type(_G.CBRCHM._getWorldTick) == "function")
        and _G.CBRCHM._getWorldTick() or nil
end

local _refreshJournalFromDisk
local _syncProfileFromCommittedJournal
local _hasPendingDeltas
local _isNonNegInt

local function _parseCheckpointToken(tok)
    if type(tok) ~= "string" or tok == "" then return nil end
    local tRun, tSeqS, tNonceS = tok:match("^<CEBGTOK:([^#<>]+)#(%d+)#(%d+)>$")
    if not tRun then return nil end
    local tSeq, tNonce = tonumber(tSeqS), tonumber(tNonceS)
    if not _isNonNegInt(tSeq) or tSeq < 1 or not _isNonNegInt(tNonce) or tNonce < 1 then return nil end
    return tRun, tSeq, tNonce
end

local function _clearPendingQuit()
    CBRIRN._state.pendingQuit = nil
end

local function _clearUnsavedQuitConfirm()
    CBRIRN._state.unsavedQuitConfirm = nil
end

local function _clearDeferredQuit()
    _clearPendingQuit()
    _clearUnsavedQuitConfirm()
end

local function _armQuitWithoutSave(notifyMsg)
    local st = CBRIRN._state
    local pq = st.pendingQuit
    if type(pq) ~= "table" or type(pq.fn) ~= "function" then return end
    st.pendingQuit = nil
    st.unsavedQuitConfirm = {
        fn = pq.fn,
        self = pq.self,
        args = pq.args or {},
        armedUntil = _nowEpoch() + 15,
    }
    local chm = _G.CBRCHM
    if type(chm) == "table" and type(chm._notify) == "function" then
        pcall(chm._notify, "ironman_quit_retry", notifyMsg or "Ironman checkpoint failed. Press Quit again within 15 seconds to quit without saving.")
    end
end

local function _fireDeferredQuitIfCommitted(committedSeq)
    local st = CBRIRN._state
    local pq = st.pendingQuit
    if type(pq) ~= "table" or type(pq.fn) ~= "function" then return false end
    if pq.seq == nil or (tonumber(committedSeq) or 0) ~= tonumber(pq.seq) then
        return false
    end
    local fn, qSelf, qArgs = pq.fn, pq.self, pq.args or {}
    _clearDeferredQuit()
    local unpackFn = table.unpack or unpack
    local prev = st._inInternalQuit
    st._inInternalQuit = true
    pcall(fn, qSelf, unpackFn(qArgs))
    st._inInternalQuit = prev
    return true
end

function CBRIRN.ConfirmQuitWithoutSave()
    local st = CBRIRN._state
    local uc = st.unsavedQuitConfirm
    if type(uc) ~= "table" or type(uc.fn) ~= "function" or uc.armedUntil == nil or _nowEpoch() > uc.armedUntil then
        _clearUnsavedQuitConfirm()
        return false
    end
    local fn, qSelf, qArgs = uc.fn, uc.self, uc.args or {}
    _clearDeferredQuit()
    local unpackFn = table.unpack or unpack
    local prev = st._inInternalQuit
    st._inInternalQuit = true
    pcall(fn, qSelf, unpackFn(qArgs))
    st._inInternalQuit = prev
    return true
end

local function _refreshForeignCombatWatch(j)
    local st = CBRIRN._state
    if type(j) ~= "table" then return end
    local cs = _normalizeCombatSessions(j)
    local hb = (type(j.combatHeartbeats) == "table") and j.combatHeartbeats or {}
    local watch = {}
    for ck, cv in pairs(cs) do
        if (cv % 2) == 1 and ck ~= "_legacy" and ck ~= CBRIRN._sessionSalt then
            watch[ck] = { seq = cv, hb = tonumber(hb[ck]) or 0 }
        end
    end
    st.foreignCombatWatch = watch
end

function CBRIRN.IsJournalVerified(profile)
    if (tonumber(profile and profile.ironman) or 0) ~= 1 then return true end
    local st = CBRIRN._state
    if st.journalQuarantined then return false end
    if profile.journalContinuityLost == true or (tonumber(profile.manualSaveFallbackUsed) or 0) ~= 0 then
        return false
    end
    -- Check loadedCheckedForRun BEFORE refreshing from disk so pre-tick EmitCurrent()
    -- runs SyncOnLoad() (charging rollback/combat penalties) before claiming verification.
    if st.loadedCheckedForRun ~= profile.runId then return false end
    local diskJ, diskSt = _refreshJournalFromDisk(profile)
    if diskSt ~= "ok" or not diskJ then return false end
    if (tonumber(diskJ.ironman) or 0) ~= 1 then return false end
    if (tonumber(diskJ.journalContinuityLost) or 0) ~= 0 or (tonumber(diskJ.manualSaveFallbackUsed) or 0) ~= 0 then
        return false
    end
    local jSeq = tonumber(diskJ.activeSnapshotSeq) or 0
    local jTok = (type(diskJ.committedToken) == "string" and diskJ.committedToken ~= "") and diskJ.committedToken or nil
    local loadSeq = (profile._loadedWorldSeq ~= nil) and (tonumber(profile._loadedWorldSeq) or 0) or (tonumber(profile.activeSnapshotSeq) or 0)
    local loadTok = (profile._loadedWorldToken ~= nil and profile._loadedWorldToken ~= "") and profile._loadedWorldToken
        or ((type(profile.committedCheckpointToken) == "string" and profile.committedCheckpointToken ~= "") and profile.committedCheckpointToken or nil)
    if loadSeq < jSeq then return false end
    if jSeq > 0 and jTok ~= nil then
        if loadTok ~= nil and loadTok ~= jTok then return false end
        if loadTok == nil and profile._importedFromSave == true then return false end
    end
    if _hasPendingDeltas(profile.runId, profile, diskJ) then return false end
    local dCS = _normalizeCombatSessions(diskJ)
    local myTag = CBRIRN._sessionSalt
    for ck, cv in pairs(dCS) do
        -- Defer irreversible awards while ANY foreign combat session remains unresolved (even before lease expiry).
        if (cv % 2) == 1 and ck ~= myTag then
            return false
        end
    end
    return st.loadedCheckedForRun == profile.runId
end

function CBRIRN.GetJournalPath(runId)
    local root = CBRIRN.GetProfileRoot()
    if not root or not runId or runId == "" then return nil end
    local s = _sep(root)
    return root .. s .. "Ironman" .. s .. _safeId(runId) .. ".json"
end

function CBRIRN.GetRunBackupRoot(runId)
    local root = CBRIRN.GetProfileRoot()
    if not root or not runId or runId == "" then return nil end
    local s = _sep(root)
    return root .. s .. "Ironman" .. s .. "Backups" .. s .. _safeId(runId)
end

local function _getRunLockPath(runId)
    local root = CBRIRN.GetProfileRoot()
    if not root or not runId or runId == "" then return nil end
    local s = _sep(root)
    return root .. s .. "Ironman" .. s .. ".lock_" .. _safeId(runId)
end

local function _getLeaseRelPath(runId, leaseId)
    local root = CBRIRN.GetProfileRoot()
    if not root or not runId or runId == "" or not leaseId or leaseId == "" then return nil end
    local s = _sep(root)
    return root .. s .. "Ironman" .. s .. ".rel_" .. _safeId(runId) .. "_" .. _safeId(leaseId)
end

local function _getNonceClaimPath(runId, n)
    local root = CBRIRN.GetProfileRoot()
    if not root or not runId or runId == "" or n == nil then return nil end
    local s = _sep(root)
    return root .. s .. "Ironman" .. s .. ".nonce_" .. _safeId(runId) .. "_" .. tostring(n)
end

local function _useWinKernelHandleLock(lockPath)
    return type(CBRIRN._writeOverride) ~= "function"
        and type(CBRIRN._removeFileOverride) ~= "function"
        and type(CBRIRN._readOverride) ~= "function"
        and _isWindowsPath(lockPath)
        and _hasWindowsFfi()
end

local function _winOpenExclusiveLock(lockPath)
    local w = _getWin32()
    if not w then return nil, "write_failed" end
    local okCall, h, errKind = pcall(function()
        local wBuf = w.toWide(lockPath)
        if not wBuf then return nil, "write_failed" end
        -- GENERIC_READ|GENERIC_WRITE, dwShareMode=0 (exclusive), OPEN_ALWAYS, FILE_ATTRIBUTE_TEMPORARY|FILE_FLAG_DELETE_ON_CLOSE
        local handle = w.createFile(wBuf, 0xC0000000, 0, nil, 4, 0x04000100, nil)
        if not w.isValidHandle(handle) then
            local err = tonumber(w.getErr()) or 0
            if err == 32 or err == 5 then return nil, "lock_busy" end
            return nil, "write_failed"
        end
        return handle, "ok"
    end)
    if not okCall then return nil, "write_failed" end
    return h, errKind
end

local function _winCloseHandle(handle)
    if handle == nil then return end
    local w = _getWin32()
    if not w then return end
    pcall(w.closeHandle, handle)
end

local function _parseActiveLease(raw, runId, refEpoch)
    if type(raw) ~= "string" or raw == "" or raw == "UNLOCKED" then return nil end
    local id = raw:match("id=([^\r\n]+)")
    local owner = raw:match("owner=([^\r\n]+)")
    local ep = tonumber(raw:match("epoch=(%-?%d+)"))
    if not id or id == "" or not owner or ep == nil then return nil end
    if math.abs(refEpoch - ep) >= 30 then return nil end
    local relPath = _getLeaseRelPath(runId, id)
    if not relPath then return nil end
    if CBRIRN.ReadFile(relPath) ~= nil then return nil end
    if type(CBRIRN._writeOverride) ~= "function" and CBRIRN._fileExists(relPath) then return nil end
    return { id = id, owner = owner, epoch = ep, raw = raw }
end

local function _getActiveRunLease(runId, lockPath, refEpoch)
    local bestEp = nil
    for ep = refEpoch - 29, refEpoch + 29 do
        for sIdx = 1, 32 do
            local epSlot = string.format("%s_ep%d_s%d", lockPath, ep, sIdx)
            local rawEp = CBRIRN.ReadFile(epSlot)
            if rawEp == nil then
                break
            end
            local parsed = _parseActiveLease(rawEp, runId, refEpoch)
            if not parsed then
                parsed = _parseActiveLease(CBRIRN.ReadFile(epSlot .. ".confirmed"), runId, refEpoch)
            end
            if parsed then
                parsed.sIdx = sIdx
                parsed.epSlotPath = epSlot
                -- Earliest active (epoch, sIdx) always wins so a 1s-later writer can never steal an active lease.
                if bestEp == nil
                    or parsed.epoch < bestEp.epoch
                    or (parsed.epoch == bestEp.epoch and sIdx < bestEp.sIdx) then
                    bestEp = parsed
                end
            end
        end
    end
    if bestEp ~= nil then
        return bestEp
    end
    local l1 = _parseActiveLease(CBRIRN.ReadFile(lockPath), runId, refEpoch)
    local l2 = _parseActiveLease(CBRIRN.ReadFile(lockPath .. ".confirmed"), runId, refEpoch)
    if l1 and l2 then
        if l1.id == l2.id then return l1 end
        if l1.epoch < l2.epoch then return l1 end
        if l2.epoch < l1.epoch then return l2 end
        return { conflict = true, epoch = l1.epoch }
    end
    return l1 or l2
end

local function _hasConflictingOrFutureLease(runId, lockPath, myEp, mySIdx, myId, scanHiEp)
    local epIds = {}
    for ep = myEp - 29, scanHiEp do
        for sIdx = 1, 32 do
            local epSlot = string.format("%s_ep%d_s%d", lockPath, ep, sIdx)
            local rawEp = CBRIRN.ReadFile(epSlot)
            if rawEp == nil then
                break
            end
            local parsed = _parseActiveLease(rawEp, runId, myEp)
            if not parsed then
                local confRaw = CBRIRN.ReadFile(epSlot .. ".confirmed")
                if confRaw ~= nil then
                    parsed = _parseActiveLease(confRaw, runId, math.max(myEp, ep))
                end
            end
            local rawId = rawEp:match("id=([^\r\n]+)")
            if rawId then epIds[rawId] = true end
            if ep < myEp or (ep == myEp and sIdx < mySIdx) then
                if parsed ~= nil and parsed.id ~= myId then
                    return true
                end
            elseif ep > myEp then
                if parsed ~= nil and parsed.id ~= myId then
                    return true
                end
                if CBRIRN.ReadFile(epSlot .. ".granted") ~= nil then
                    return true
                end
            end
        end
    end
    for _, lp in ipairs({ lockPath, lockPath .. ".confirmed" }) do
        local l = _parseActiveLease(CBRIRN.ReadFile(lp), runId, myEp)
        if l and l.id ~= myId and l.epoch < myEp and not epIds[l.id] then
            return true
        end
    end
    return false
end

_verifyRunLockHeld = function(runId)
    local st = CBRIRN._state
    local lk = st and st._activeRunLock
    if type(lk) ~= "table" or lk.runId ~= runId then return false end
    if lk.winHandle ~= nil then
        return true
    end
    local nowEp = _nowEpoch()
    if math.abs(nowEp - (tonumber(lk.epoch) or 0)) >= 30 then return false end
    if lk.epSlotPath ~= nil then
        if CBRIRN.ReadFile(lk.epSlotPath) ~= lk.payload then return false end
        if CBRIRN.ReadFile(lk.epConfPath) ~= lk.payload then return false end
        if CBRIRN.ReadFile(lk.epGrantedPath) ~= "1" then return false end
        if _parseActiveLease(lk.payload, runId, nowEp) == nil then return false end
        if _hasConflictingOrFutureLease(runId, lk.path, lk.epoch, lk.sIdx, lk.id, math.max(lk.epoch, nowEp) + 29) then
            return false
        end
    end
    local act = _getActiveRunLease(runId, lk.path, nowEp)
    return type(act) == "table" and act.conflict ~= true and act.id == lk.id
end

local function _atomicCreateFileExclusive(targetPath, content)
    if type(CBRIRN._writeOverride) == "function" then
        local cur = CBRIRN.ReadFile(targetPath)
        if cur ~= nil and cur ~= "UNLOCKED" then
            return "lock_busy"
        end
        if type(CBRIRN._fileExistsOverride) == "function"
            and CBRIRN._fileExistsOverride(targetPath) == true
            and cur ~= "UNLOCKED" then
            return "lock_busy"
        end
        if CBRIRN._writeOverride(targetPath, content) ~= true then
            return "write_failed"
        end
        return "ok"
    end
    if _isWindowsPath(targetPath) then
        local w = _getWin32()
        if w then
            local ok, res = pcall(w.createExclusive, targetPath, content)
            if ok and (res == "ok" or res == "lock_busy" or res == "write_failed") then
                return res
            end
            return "write_failed"
        end
        return "write_failed"
    end
    local okW, errW = CBRIRN.WriteFileAtomic(targetPath, content, false, false)
    if okW then return "ok" end
    if errW == "cas_conflict" then return "lock_busy" end
    return "write_failed"
end

local function _atomicReplaceLockFile(targetPath, content)
    if type(CBRIRN._writeOverride) == "function" then
        if CBRIRN._writeOverride(targetPath, content) ~= true then
            return "write_failed"
        end
        return "ok"
    end
    if _isWindowsPath(targetPath) then
        local w = _getWin32()
        if not w then return "write_failed" end
        local ltmp = targetPath .. "." .. _sessionTag() .. ".ltmp"
        local okW, wrote = pcall(w.writeFile, ltmp, content)
        if not (okW and wrote == true) then
            pcall(w.removeFile, ltmp)
            return "write_failed"
        end
        local moved = _winReplaceAtomic(ltmp, targetPath, true)
        if moved then
            return "ok"
        end
        pcall(w.removeFile, ltmp)
        return "write_failed"
    end
    if CBRIRN.WriteFileAtomic(targetPath, content, true) then
        return "ok"
    end
    return "write_failed"
end

local function _writeLeaseTombstone(runId, leaseId)
    local relPath = _getLeaseRelPath(runId, leaseId)
    if not relPath then return end
    if type(CBRIRN._writeOverride) == "function" then
        pcall(CBRIRN._writeOverride, relPath, "1")
    else
        pcall(CBRIRN.WriteFileAtomic, relPath, "1", true)
    end
end

local function _acquireRunLock(runId)
    local st = CBRIRN._state
    local lockPath = _getRunLockPath(runId)
    if not lockPath then return false, "write_failed" end
    if type(st._activeRunLock) == "table" and st._activeRunLock.runId == runId then
        if _verifyRunLockHeld(runId) then
            st._activeRunLock.depth = (st._activeRunLock.depth or 1) + 1
            return true
        end
        if st._activeRunLock.winHandle ~= nil then
            _winCloseHandle(st._activeRunLock.winHandle)
        end
        st._activeRunLock = nil
    end
    local nowEpoch = _nowEpoch()
    -- Mode 1: Real Windows kernel handle lock (automatic release on crash, zero stale/orphan files).
    if _useWinKernelHandleLock(lockPath) then
        local h, errK = _winOpenExclusiveLock(lockPath)
        if errK ~= "ok" or h == nil then
            return false, (errK == "lock_busy") and "lock_busy" or "write_failed"
        end
        st._activeRunLock = { runId = runId, path = lockPath, winHandle = h, epoch = nowEpoch, depth = 1 }
        return true
    end
    -- Mode 2: epoch-bucketed immutable lease sub-slots (zero .brk/.brk2 chains, zero os.remove on lock files).
    local active = _getActiveRunLease(runId, lockPath, nowEpoch)
    if active ~= nil then
        return false, "lock_busy"
    end
    CBRIRN._leaseSeq = (CBRIRN._leaseSeq or 0) + 1
    local leaseId = string.format("%s_%d_%d", _sessionTag(), nowEpoch, CBRIRN._leaseSeq)
    local payload = string.format("id=%s\nowner=%s\nepoch=%d", leaseId, _sessionTag(), nowEpoch)
    local wr1 = _atomicReplaceLockFile(lockPath, payload)
    if wr1 ~= "ok" then
        return false, "write_failed"
    end
    local post1Now = _nowEpoch()
    if math.abs(post1Now - nowEpoch) >= 30 then
        _writeLeaseTombstone(runId, leaseId)
        return false, "lock_busy"
    end
    local epSlotPath, epConfPath, mySIdx = nil, nil, nil
    for sIdx = 1, 32 do
        local cand = string.format("%s_ep%d_s%d", lockPath, nowEpoch, sIdx)
        local cRes = _atomicCreateFileExclusive(cand, payload)
        if cRes == "ok" then
            if CBRIRN.ReadFile(cand) == payload then
                epSlotPath = cand
                epConfPath = cand .. ".confirmed"
                mySIdx = sIdx
                break
            end
        elseif cRes == "write_failed" then
            _writeLeaseTombstone(runId, leaseId)
            return false, "write_failed"
        end
    end
    if epSlotPath == nil then
        _writeLeaseTombstone(runId, leaseId)
        return false, "lock_busy"
    end
    local postSlotNow = _nowEpoch()
    if math.abs(postSlotNow - nowEpoch) >= 30
        or _hasConflictingOrFutureLease(runId, lockPath, nowEpoch, mySIdx, leaseId, math.max(nowEpoch, postSlotNow) + 29) then
        _writeLeaseTombstone(runId, leaseId)
        return false, "lock_busy"
    end
    local wr2 = _atomicCreateFileExclusive(epConfPath, payload)
    if wr2 ~= "ok" then
        _writeLeaseTombstone(runId, leaseId)
        return false, (wr2 == "lock_busy") and "lock_busy" or "write_failed"
    end
    local post2Now = _nowEpoch()
    if math.abs(post2Now - nowEpoch) >= 30
        or CBRIRN.ReadFile(epSlotPath) ~= payload
        or CBRIRN.ReadFile(epConfPath) ~= payload
        or _parseActiveLease(payload, runId, post2Now) == nil
        or _hasConflictingOrFutureLease(runId, lockPath, nowEpoch, mySIdx, leaseId, math.max(nowEpoch, post2Now) + 29) then
        _writeLeaseTombstone(runId, leaseId)
        return false, "lock_busy"
    end
    local epGrantedPath = epSlotPath .. ".granted"
    local wr3 = _atomicCreateFileExclusive(epGrantedPath, "1")
    if wr3 ~= "ok" then
        _writeLeaseTombstone(runId, leaseId)
        return false, (wr3 == "lock_busy") and "lock_busy" or "write_failed"
    end
    local post3Now = _nowEpoch()
    if math.abs(post3Now - nowEpoch) >= 30
        or CBRIRN.ReadFile(epGrantedPath) ~= "1"
        or _hasConflictingOrFutureLease(runId, lockPath, nowEpoch, mySIdx, leaseId, math.max(nowEpoch, post3Now) + 29) then
        _writeLeaseTombstone(runId, leaseId)
        return false, "lock_busy"
    end
    local bestNow = _getActiveRunLease(runId, lockPath, post3Now)
    if type(bestNow) ~= "table" or bestNow.conflict == true or bestNow.id ~= leaseId then
        _writeLeaseTombstone(runId, leaseId)
        return false, "lock_busy"
    end
    st._activeRunLock = {
        runId = runId,
        path = lockPath,
        epSlotPath = epSlotPath,
        epConfPath = epConfPath,
        epGrantedPath = epGrantedPath,
        sIdx = mySIdx,
        id = leaseId,
        epoch = nowEpoch,
        payload = payload,
        depth = 1,
    }
    return true
end

local function _releaseRunLock(runId)
    local st = CBRIRN._state
    local lk = st and st._activeRunLock
    if type(lk) ~= "table" or lk.runId ~= runId then return end
    lk.depth = (lk.depth or 1) - 1
    if lk.depth > 0 then return end
    st._activeRunLock = nil
    if lk.winHandle ~= nil then
        _winCloseHandle(lk.winHandle)
        return
    end
    -- Tombstone release never deletes or overwrites lockPath/confPath so a stalled release
    -- cannot remove another session's newly acquired lock.
    _writeLeaseTombstone(runId, lk.id)
end

function CBRIRN.WithRunLock(runId, fn)
    if not runId or runId == "" or type(fn) ~= "function" then return false, "invalid_args" end
    local root = CBRIRN.GetProfileRoot()
    if not root or not CBRIRN._ensureDir(root .. _sep(root) .. "Ironman") then
        return false, "write_failed"
    end
    local okL, errL = _acquireRunLock(runId)
    if not okL then return false, errL end
    local okC, r1, r2 = pcall(fn)
    _releaseRunLock(runId)
    if not okC then return false, r1 end
    return r1, r2
end

function CBRIRN.HasAnyRunArtifacts(runId)
    if not runId or runId == "" then return false end
    local jp = CBRIRN.GetJournalPath(runId)
    if jp then
        if CBRIRN.ReadFile(jp) ~= nil or CBRIRN._fileExists(jp) then
            return true
        end
        if type(CBRIRN._writeOverride) ~= "function" and type(CBRIRN._fileExistsOverride) ~= "function"
            and _winPathExistsPositive(jp) then
            return true
        end
    end
    local lp = _getRunLockPath(runId)
    if lp then
        local lv = CBRIRN.ReadFile(lp)
        if lv ~= nil and lv ~= "UNLOCKED" then
            return true
        end
        if type(CBRIRN._writeOverride) ~= "function" and type(CBRIRN._fileExistsOverride) ~= "function"
            and _winPathExistsPositive(lp) then
            return true
        end
    end
    local broot = CBRIRN.GetRunBackupRoot(runId)
    if broot then
        if type(CBRIRN._writeOverride) ~= "function" and type(CBRIRN._fileExistsOverride) ~= "function"
            and _winPathExistsPositive(broot) then
            return true
        end
        local s = _sep(broot)
        if CBRIRN._dirExists(broot)
            or CBRIRN._dirExists(broot .. s .. "interval-cur")
            or CBRIRN._dirExists(broot .. s .. "interval-prev") then
            return true
        end
        if type(CBRIRN._readOverride) == "function" or (type(io) == "table" and type(io.open) == "function") then
            local mr = CBRIRN.ReadFile(broot .. s .. CBRIRN.RUN_MARKER_FILE)
            local mc = CBRIRN.ReadFile(broot .. s .. "interval-cur" .. s .. CBRIRN.RUN_MARKER_FILE)
            local mp = CBRIRN.ReadFile(broot .. s .. "interval-prev" .. s .. CBRIRN.RUN_MARKER_FILE)
            if (type(mr) == "string" and mr ~= "") or (type(mc) == "string" and mc ~= "") or (type(mp) == "string" and mp ~= "") then
                return true
            end
        end
        for ch = 1, 25 do
            local chDir = string.format("%s%schapter-%02d", broot, s, ch)
            if CBRIRN._dirExists(chDir) then return true end
            local mch = CBRIRN.ReadFile(chDir .. s .. CBRIRN.RUN_MARKER_FILE)
            if type(mch) == "string" and mch ~= "" then return true end
        end
        if type(CBRIRN._listDirOverride) == "function" then
            local okL, entries = pcall(CBRIRN._listDirOverride, broot)
            if okL and type(entries) == "table" and #entries > 0 then
                return true
            end
        end
    end
    return false
end

local _setRetryBackoff
local _isInRetryBackoff
local _quickSaveCandidateDirs
local _inspectSlotBaseline

local function _newJsonObj(src)
    local t = setmetatable({}, { __json_object = true })
    if type(src) == "table" then
        for k, v in pairs(src) do t[k] = v end
    end
    return t
end

local function _cloneJournal(j)
    local out = {}
    for k, v in pairs(j) do
        if k == "emittedCampaigns" then
            local sub = _newJsonObj()
            if type(v) == "table" then
                for sk, sv in pairs(v) do
                    if type(sk) == "string" and sk ~= "" and sk:find("%c") == nil and sv == true then
                        sub[sk] = true
                    end
                end
            end
            out[k] = sub
        elseif k == "flushedBatches" or k == "combatSessions" or k == "combatHeartbeats" then
            local sub = _newJsonObj()
            if type(v) == "table" then
                for sk, sv in pairs(v) do
                    if type(sk) == "string" and sk ~= "" and sk:find("%c") == nil and type(sv) == "number" and sv >= 0 and math.floor(sv) == sv and sv <= _MAX_JOURNAL_INT then
                        sub[sk] = sv
                    end
                end
            end
            out[k] = sub
        elseif type(v) == "table" then
            local sub = {}
            for sk, sv in pairs(v) do sub[sk] = sv end
            out[k] = sub
        else
            out[k] = v
        end
    end
    if out.emittedCampaigns == nil then out.emittedCampaigns = _newJsonObj() end
    if out.flushedBatches == nil then out.flushedBatches = _newJsonObj() end
    if out.combatSessions == nil then out.combatSessions = _newJsonObj() end
    if out.combatHeartbeats == nil then out.combatHeartbeats = _newJsonObj() end
    return out
end

function CBRIRN.IsInRetryBackoff()
    return _isInRetryBackoff()
end

_isNonNegInt = function(v)
    return type(v) == "number" and v == v and v >= 0 and v <= _MAX_JOURNAL_INT and math.floor(v) == v
end

local function _validateJournalTable(decoded, expectedRunId)
    if type(decoded) ~= "table" then return false end
    if type(decoded.runId) ~= "string" or decoded.runId ~= expectedRunId or decoded.runId:find("%c") ~= nil then
        return false
    end
    local mt = getmetatable(decoded)
    if type(mt) == "table" then
        if type(mt.__json_nulls) == "table" and next(mt.__json_nulls) ~= nil then return false end
        if type(mt.__json_non_int) == "table" and next(mt.__json_non_int) ~= nil then return false end
    end
    if not (_isNonNegInt(decoded.deaths)
        and _isNonNegInt(decoded.emergencyReloads)
        and _isNonNegInt(decoded.consoleInterventions)
        and _isNonNegInt(decoded.activeSnapshotSeq)
        and (decoded.ironman == 0 or decoded.ironman == 1)) then
        return false
    end
    if decoded.schema ~= nil and not _isNonNegInt(decoded.schema) then return false end
    if decoded.lastChapter ~= nil and not _isNonNegInt(decoded.lastChapter) then return false end
    if decoded.lastIssuedNonce ~= nil and not _isNonNegInt(decoded.lastIssuedNonce) then return false end
    if decoded.dirtyCombat ~= nil and decoded.dirtyCombat ~= 0 and decoded.dirtyCombat ~= 1 then return false end
    if decoded.journalContinuityLost ~= nil and decoded.journalContinuityLost ~= 0 and decoded.journalContinuityLost ~= 1 then return false end
    if decoded.manualSaveFallbackUsed ~= nil and decoded.manualSaveFallbackUsed ~= 0 and decoded.manualSaveFallbackUsed ~= 1 then return false end
    if decoded.updatedAt ~= nil and not _isNonNegInt(decoded.updatedAt) then return false end
    if decoded.committedToken ~= nil and (type(decoded.committedToken) ~= "string" or decoded.committedToken:find("%c") ~= nil) then
        return false
    end
    if decoded.prevCommittedToken ~= nil and (type(decoded.prevCommittedToken) ~= "string" or decoded.prevCommittedToken:find("%c") ~= nil) then
        return false
    end
    local tok = (type(decoded.committedToken) == "string") and decoded.committedToken or ""
    local seq = decoded.activeSnapshotSeq
    local lastNonce = tonumber(decoded.lastIssuedNonce) or 0
    if tok ~= "" then
        local tRun, tSeq, tNonce = _parseCheckpointToken(tok)
        if not tRun or tRun ~= expectedRunId or tSeq ~= seq or seq < 1 or tNonce < 1 or tNonce > lastNonce then
            return false
        end
    elseif seq > 0 and (tonumber(decoded.journalContinuityLost) or 0) ~= 1 and (tonumber(decoded.manualSaveFallbackUsed) or 0) ~= 1 then
        return false
    end
    local pTok = (type(decoded.prevCommittedToken) == "string") and decoded.prevCommittedToken or ""
    if pTok ~= "" then
        local pRun, pSeq, pNonce = _parseCheckpointToken(pTok)
        if not pRun or pRun ~= expectedRunId or pSeq < 1 or pSeq >= seq or pNonce < 1 or pNonce > lastNonce then
            return false
        end
    end
    if decoded.emittedCampaigns ~= nil then
        if type(decoded.emittedCampaigns) ~= "table" then return false end
        local emMt = getmetatable(decoded.emittedCampaigns)
        if type(emMt) == "table" then
            if emMt.__json_array == true then return false end
            if type(emMt.__json_nulls) == "table" and next(emMt.__json_nulls) ~= nil then return false end
            if type(emMt.__json_non_int) == "table" and next(emMt.__json_non_int) ~= nil then return false end
        end
        for ek, ev in pairs(decoded.emittedCampaigns) do
            if type(ek) ~= "string" or ek == "" or ek:find("%c") ~= nil or ev ~= true then
                return false
            end
        end
    end
    if decoded.flushedBatches ~= nil then
        if type(decoded.flushedBatches) ~= "table" then return false end
        local fbMt = getmetatable(decoded.flushedBatches)
        if type(fbMt) == "table" then
            if fbMt.__json_array == true then return false end
            if type(fbMt.__json_nulls) == "table" and next(fbMt.__json_nulls) ~= nil then return false end
            if type(fbMt.__json_non_int) == "table" and next(fbMt.__json_non_int) ~= nil then return false end
        end
        for fk, fv in pairs(decoded.flushedBatches) do
            if type(fk) ~= "string" or fk == "" or fk:find("%c") ~= nil or not _isNonNegInt(fv) then
                return false
            end
        end
    end
    if decoded.combatSessions ~= nil then
        if type(decoded.combatSessions) ~= "table" then return false end
        local csMt = getmetatable(decoded.combatSessions)
        if type(csMt) == "table" then
            if csMt.__json_array == true then return false end
            if type(csMt.__json_nulls) == "table" and next(csMt.__json_nulls) ~= nil then return false end
            if type(csMt.__json_non_int) == "table" and next(csMt.__json_non_int) ~= nil then return false end
        end
        for ck, cv in pairs(decoded.combatSessions) do
            if type(ck) ~= "string" or ck == "" or ck:find("%c") ~= nil or not _isNonNegInt(cv) then
                return false
            end
        end
    end
    if decoded.combatHeartbeats ~= nil then
        if type(decoded.combatHeartbeats) ~= "table" then return false end
        local hbMt = getmetatable(decoded.combatHeartbeats)
        if type(hbMt) == "table" then
            if hbMt.__json_array == true then return false end
            if type(hbMt.__json_nulls) == "table" and next(hbMt.__json_nulls) ~= nil then return false end
            if type(hbMt.__json_non_int) == "table" and next(hbMt.__json_non_int) ~= nil then return false end
        end
        for hk, hv in pairs(decoded.combatHeartbeats) do
            if type(hk) ~= "string" or hk == "" or hk:find("%c") ~= nil or not _isNonNegInt(hv) then
                return false
            end
        end
    end
    return true
end

local function _anyOddCombatSession(cs)
    if type(cs) ~= "table" then return false end
    for _, v in pairs(cs) do
        local n = tonumber(v) or 0
        if (n % 2) == 1 then return true end
    end
    return false
end

_normalizeCombatSessions = function(jTbl)
    local cs = _newJsonObj(type(jTbl) == "table" and type(jTbl.combatSessions) == "table" and jTbl.combatSessions or nil)
    if type(jTbl) == "table" and (tonumber(jTbl.dirtyCombat) or 0) ~= 0 and not _anyOddCombatSession(cs) then
        local lv = math.max(1, tonumber(cs["_legacy"]) or 0)
        if (lv % 2) == 0 then lv = lv + 1 end
        cs["_legacy"] = lv
    end
    return cs
end

local function _areAllQuickSaveSlotsHealthy()
    if type(CBRIRN._saveSignatureOverride) == "function" or type(CBRIRN._requestSaveOverride) == "function" then
        return true
    end
    local qCands, qListedOk = _quickSaveCandidateDirs()
    if not qListedOk and (type(CBRIRN._listDirOverride) == "function" or (type(CBRIRN._readOverride) ~= "function" and type(CBRIRN._writeOverride) ~= "function")) then
        return false
    end
    for _, qCand in ipairs(qCands) do
        local qBase = _inspectSlotBaseline(qCand)
        if not qBase.ok then
            return false
        end
    end
    return true
end

local function _iterProfileBatches(profile)
    local out = {}
    if type(profile) ~= "table" then return out end
    if type(profile._irnBatches) == "table" and next(profile._irnBatches) ~= nil then
        for bId, b in pairs(profile._irnBatches) do
            if type(bId) == "string" and bId ~= "" and type(b) == "table" then
                out[bId] = b
            end
        end
        return out
    end
    local u = type(profile._irnUncommitted) == "table" and profile._irnUncommitted or nil
    if u and ((tonumber(u.deaths) or 0) > 0 or (tonumber(u.emergencyReloads) or 0) > 0 or (tonumber(u.consoleInterventions) or 0) > 0) then
        local uid = (type(u.id) == "string" and u.id ~= "") and u.id or ""
        out[uid] = {
            id = uid,
            deaths = tonumber(u.deaths) or 0,
            emergencyReloads = tonumber(u.emergencyReloads) or 0,
            consoleInterventions = tonumber(u.consoleInterventions) or 0,
        }
    end
    return out
end

local function _ensureProfileBatch(profile, batchId)
    profile._irnBatches = type(profile._irnBatches) == "table" and profile._irnBatches or {}
    local b = profile._irnBatches[batchId]
    if type(b) ~= "table" then
        b = { id = batchId, deaths = 0, emergencyReloads = 0, consoleInterventions = 0 }
        profile._irnBatches[batchId] = b
    end
    return b
end

local function _syncLegacyUncommittedView(profile)
    local batches = _iterProfileBatches(profile)
    local totalD, totalR, totalC = 0, 0, 0
    local onlyId, n = nil, 0
    for bId, b in pairs(batches) do
        local d = tonumber(b.deaths) or 0
        local r = tonumber(b.emergencyReloads) or 0
        local c = tonumber(b.consoleInterventions) or 0
        if d > 0 or r > 0 or c > 0 then
            totalD = totalD + d
            totalR = totalR + r
            totalC = totalC + c
            onlyId = bId
            n = n + 1
        end
    end
    if n == 0 then
        profile._irnUncommitted = nil
    else
        profile._irnUncommitted = {
            id = (n == 1 and onlyId ~= "") and onlyId or nil,
            deaths = totalD,
            emergencyReloads = totalR,
            consoleInterventions = totalC,
        }
    end
end

local function _ensureCommittedBase(profile)
    if type(profile._committedBase) ~= "table" then
        local batches = _iterProfileBatches(profile)
        local sumD, sumR, sumC = 0, 0, 0
        for _, b in pairs(batches) do
            sumD = sumD + (tonumber(b.deaths) or 0)
            sumR = sumR + (tonumber(b.emergencyReloads) or 0)
            sumC = sumC + (tonumber(b.consoleInterventions) or 0)
        end
        profile._committedBase = {
            deaths = math.max(0, (tonumber(profile.deaths) or 0) - sumD),
            emergencyReloads = math.max(0, (tonumber(profile.emergencyReloads) or 0) - sumR),
            consoleInterventions = math.max(0, (tonumber(profile.consoleInterventions) or 0) - sumC),
        }
    end
    return profile._committedBase
end

local function _remDelta(tbl, field, tag, flushed)
    if type(tbl) ~= "table" then return 0 end
    local raw = tonumber(tbl[field]) or 0
    if raw <= 0 then return 0 end
    local id = (type(tbl.id) == "string" and tbl.id ~= "") and tbl.id or nil
    if not id or type(flushed) ~= "table" then return raw end
    local already = tonumber(flushed[id .. ":" .. tag]) or 0
    return math.max(0, raw - already)
end

local function _iterQuarantineBatches(runId)
    local qEntry = CBRIRN._quarantineDeltas and CBRIRN._quarantineDeltas[runId] or nil
    if type(qEntry) ~= "table" then return {} end
    if type(qEntry.batches) == "table" then
        return qEntry.batches
    end
    local out = {}
    if type(qEntry.id) == "string" and qEntry.id ~= "" then
        out[qEntry.id] = qEntry
    elseif (tonumber(qEntry.deaths) or 0) > 0
        or (tonumber(qEntry.emergencyReloads) or 0) > 0
        or (tonumber(qEntry.consoleInterventions) or 0) > 0 then
        out[""] = qEntry
    end
    return out
end

local function _ensureQuarantineBatch(runId, batchId)
    CBRIRN._quarantineDeltas = CBRIRN._quarantineDeltas or {}
    local qEntry = CBRIRN._quarantineDeltas[runId]
    if type(qEntry) ~= "table" or type(qEntry.batches) ~= "table" then
        local migrated = _iterQuarantineBatches(runId)
        qEntry = { batches = migrated }
        CBRIRN._quarantineDeltas[runId] = qEntry
    end
    local b = qEntry.batches[batchId]
    if type(b) ~= "table" then
        b = { id = batchId, deaths = 0, emergencyReloads = 0, consoleInterventions = 0 }
        qEntry.batches[batchId] = b
    end
    return b
end

local function _effectiveDeltas(runId, profile, diskJ)
    local flushed = (type(diskJ) == "table" and type(diskJ.flushedBatches) == "table") and diskJ.flushedBatches or nil
    local qBatches = _iterQuarantineBatches(runId)
    local pBatches = _iterProfileBatches(profile)
    local allIds = {}
    for bId, _ in pairs(qBatches) do allIds[bId] = true end
    for bId, _ in pairs(pBatches) do allIds[bId] = true end
    local function comb(field, tag)
        local total = 0
        local qAny = false
        local pAny = false
        for bId, _ in pairs(allIds) do
            local rq = _remDelta(qBatches[bId], field, tag, flushed)
            local rp = _remDelta(pBatches[bId], field, tag, flushed)
            if rq > 0 then qAny = true end
            if rp > 0 then pAny = true end
            total = total + math.max(rq, rp)
        end
        return total, qAny, pAny
    end
    local effD, qD, pD = comb("deaths", "d")
    local effR, qR, pR = comb("emergencyReloads", "r")
    local effC, qC, pC = comb("consoleInterventions", "c")
    return effD, effR, effC, (qD or qR or qC), (pD or pR or pC)
end

local function _recordFlushedBatches(jTarget, runId, profile)
    jTarget.flushedBatches = _newJsonObj(jTarget.flushedBatches)
    local fb = jTarget.flushedBatches
    local function mark(tbl)
        if type(tbl) ~= "table" then return end
        local id = (type(tbl.id) == "string" and tbl.id ~= "") and tbl.id or nil
        if not id then return end
        local function setField(field, tag)
            local raw = tonumber(tbl[field]) or 0
            if raw > 0 then
                local k = id .. ":" .. tag
                local prev = tonumber(fb[k]) or 0
                fb[k] = math.min(_MAX_JOURNAL_INT, math.max(prev, raw))
            end
        end
        setField("deaths", "d")
        setField("emergencyReloads", "r")
        setField("consoleInterventions", "c")
    end
    for _, qb in pairs(_iterQuarantineBatches(runId)) do
        mark(qb)
    end
    for _, pb in pairs(_iterProfileBatches(profile)) do
        mark(pb)
    end
end

local function _allocLiveBatchId(runId)
    CBRIRN._batchSeq = (CBRIRN._batchSeq or 0) + 1
    return string.format("%s@%d#%s", tostring(runId), _nowEpoch(), _sessionTag())
end

_hasPendingDeltas = function(runId, profile, diskJ)
    local refJ = diskJ or (CBRIRN._state and CBRIRN._state.journal)
    local effD, effR, effC = _effectiveDeltas(runId, profile, refJ)
    if effD > 0 or effR > 0 or effC > 0 then
        return true
    end
    if type(profile) == "table" then
        if (tonumber(profile._pendingLoadReload) or 0) > 0 or profile._needClearDirtyCombat == true then
            return true
        end
        if (tonumber(profile.manualSaveFallbackUsed) or 0) ~= 0 and (tonumber(refJ and refJ.manualSaveFallbackUsed) or 0) ~= 1 then
            return true
        end
        if profile.journalContinuityLost == true and (tonumber(refJ and refJ.journalContinuityLost) or 0) ~= 1 then
            return true
        end
        if type(profile.emittedCampaigns) == "table" then
            local jEm = (type(refJ) == "table" and type(refJ.emittedCampaigns) == "table") and refJ.emittedCampaigns or nil
            for k, v in pairs(profile.emittedCampaigns) do
                if type(k) == "string" and k ~= "" and k:find("%c") == nil and v == true and not (jEm and jEm[k] == true) then
                    return true
                end
            end
        end
    end
    return false
end
CBRIRN._hasPendingDeltas = _hasPendingDeltas

_syncProfileFromCommittedJournal = function(profile, diskJ)
    if type(profile) ~= "table" or type(diskJ) ~= "table" then return end
    local st = CBRIRN._state
    if st.loadPenaltyEvaluatedForProfile ~= profile and profile._initialLoadSeq == nil then
        profile._initialLoadSeq = tonumber(profile.activeSnapshotSeq) or 0
    end
    local base = _ensureCommittedBase(profile)
    local flushed = (type(diskJ.flushedBatches) == "table") and diskJ.flushedBatches or nil
    -- Adopt un-flushed quarantine batches onto profile so re-exporting carries exact batch IDs.
    for bId, qb in pairs(_iterQuarantineBatches(profile.runId)) do
        if _remDelta(qb, "deaths", "d", flushed) > 0
            or _remDelta(qb, "emergencyReloads", "r", flushed) > 0
            or _remDelta(qb, "consoleInterventions", "c", flushed) > 0 then
            local pb = _ensureProfileBatch(profile, bId)
            pb.deaths = math.max(tonumber(pb.deaths) or 0, tonumber(qb.deaths) or 0)
            pb.emergencyReloads = math.max(tonumber(pb.emergencyReloads) or 0, tonumber(qb.emergencyReloads) or 0)
            pb.consoleInterventions = math.max(tonumber(pb.consoleInterventions) or 0, tonumber(qb.consoleInterventions) or 0)
        end
    end
    local effD, effR, effC, qAny, pAny = _effectiveDeltas(profile.runId, profile, diskJ)
    local lr = tonumber(profile._pendingLoadReload) or 0
    base.deaths = math.max(base.deaths, tonumber(diskJ.deaths) or 0)
    base.consoleInterventions = math.max(base.consoleInterventions, tonumber(diskJ.consoleInterventions) or 0)
    base.emergencyReloads = math.max(base.emergencyReloads, tonumber(diskJ.emergencyReloads) or 0)
    profile.deaths = math.min(_MAX_JOURNAL_INT, base.deaths + effD)
    profile.consoleInterventions = math.min(_MAX_JOURNAL_INT, base.consoleInterventions + effC)
    profile.emergencyReloads = math.min(_MAX_JOURNAL_INT, base.emergencyReloads + effR + lr)
    if not pAny then
        profile._irnBatches = nil
        profile._irnUncommitted = nil
    else
        -- Prune fully flushed batches from profile._irnBatches so future exports stay compact.
        if type(profile._irnBatches) == "table" then
            for bId, pb in pairs(profile._irnBatches) do
                if _remDelta(pb, "deaths", "d", flushed) == 0
                    and _remDelta(pb, "emergencyReloads", "r", flushed) == 0
                    and _remDelta(pb, "consoleInterventions", "c", flushed) == 0 then
                    profile._irnBatches[bId] = nil
                end
            end
        end
        _syncLegacyUncommittedView(profile)
    end
    if not qAny and CBRIRN._quarantineDeltas then CBRIRN._quarantineDeltas[profile.runId] = nil end
    profile.activeSnapshotSeq = math.max(tonumber(profile.activeSnapshotSeq) or 0, tonumber(diskJ.activeSnapshotSeq) or 0)
    profile.emittedCampaigns = type(profile.emittedCampaigns) == "table" and profile.emittedCampaigns or {}
    if type(diskJ.emittedCampaigns) == "table" then
        for k, v in pairs(diskJ.emittedCampaigns) do
            if type(k) == "string" and v == true then profile.emittedCampaigns[k] = true end
        end
    end
end

local function _mergeJournalStates(baseJ, incomingJ, allowRollback, opts)
    local out = _cloneJournal(baseJ)
    if type(incomingJ) ~= "table" then
        return out
    end
    local baseFB = (type(baseJ.flushedBatches) == "table") and baseJ.flushedBatches or nil
    local function _unflushedBatchGain(suffix)
        local gain = 0
        if type(incomingJ.flushedBatches) == "table" then
            local tail = ":" .. suffix
            local tlen = #tail
            for k, v in pairs(incomingJ.flushedBatches) do
                if type(k) == "string" and #k > tlen and k:sub(-tlen) == tail and _isNonNegInt(v) then
                    local prev = (baseFB and tonumber(baseFB[k])) or 0
                    if v > prev then gain = gain + (v - prev) end
                end
            end
        end
        return gain
    end
    local gainD = _unflushedBatchGain("d")
    local gainR = _unflushedBatchGain("r")
    local gainC = _unflushedBatchGain("c")
    out.deaths = math.min(_MAX_JOURNAL_INT, math.max(tonumber(incomingJ.deaths) or 0, (tonumber(baseJ.deaths) or 0) + gainD))
    out.emergencyReloads = math.min(_MAX_JOURNAL_INT, math.max(tonumber(incomingJ.emergencyReloads) or 0, (tonumber(baseJ.emergencyReloads) or 0) + gainR))
    out.consoleInterventions = math.min(_MAX_JOURNAL_INT, math.max(tonumber(incomingJ.consoleInterventions) or 0, (tonumber(baseJ.consoleInterventions) or 0) + gainC))

    local baseCS = _normalizeCombatSessions(baseJ)
    local inCS = _normalizeCombatSessions(incomingJ)
    local mergedCS = _newJsonObj()
    for ck, cv in pairs(baseCS) do
        mergedCS[ck] = math.max(tonumber(mergedCS[ck]) or 0, tonumber(cv) or 0)
    end
    for ck, cv in pairs(inCS) do
        mergedCS[ck] = math.max(tonumber(mergedCS[ck]) or 0, tonumber(cv) or 0)
    end
    local mergedHB = _newJsonObj()
    if type(baseJ.combatHeartbeats) == "table" then
        for hk, hv in pairs(baseJ.combatHeartbeats) do
            if _isNonNegInt(hv) then mergedHB[hk] = math.max(tonumber(mergedHB[hk]) or 0, hv) end
        end
    end
    if type(incomingJ.combatHeartbeats) == "table" then
        for hk, hv in pairs(incomingJ.combatHeartbeats) do
            if _isNonNegInt(hv) then mergedHB[hk] = math.max(tonumber(mergedHB[hk]) or 0, hv) end
        end
    end
    if type(opts) == "table" and type(opts.clearCombatSnapshot) == "table" then
        local nowEp = _nowEpoch()
        local clearedMap = {}
        for ck, snapVal in pairs(opts.clearCombatSnapshot) do
            local expSeq = (type(snapVal) == "table") and tonumber(snapVal.seq) or tonumber(snapVal)
            local expHb = (type(snapVal) == "table") and (tonumber(snapVal.hb) or 0) or nil
            local cv = tonumber(mergedCS[ck])
            local curHb = tonumber(mergedHB[ck]) or 0
            local renewed = (expHb ~= nil and ck ~= "_legacy" and curHb > 0 and curHb > expHb and (nowEp - curHb) < CBRIRN.COMBAT_LEASE_SECONDS)
            if cv ~= nil and expSeq ~= nil and cv == expSeq and (cv % 2) == 1 and not renewed then
                mergedCS[ck] = cv + 1
                mergedHB[ck] = 0
                clearedMap[ck] = cv
            end
        end
        if opts.applyLeaseReloadInLock == true and next(clearedMap) ~= nil then
            local snapKeys = {}
            for ck, cv in pairs(clearedMap) do
                snapKeys[#snapKeys + 1] = tostring(ck) .. "@" .. tostring(cv)
            end
            table.sort(snapKeys)
            local leaseBatchKey = "lease:" .. tostring(out.runId) .. ":" .. table.concat(snapKeys, ",") .. ":r"
            out.flushedBatches = _newJsonObj(out.flushedBatches)
            if (tonumber(out.flushedBatches[leaseBatchKey]) or 0) < 1 then
                out.flushedBatches[leaseBatchKey] = 1
                out.emergencyReloads = math.min(_MAX_JOURNAL_INT, (tonumber(out.emergencyReloads) or 0) + 1)
            end
        end
        if type(opts.reassertOwnerTag) == "string" and opts.reassertOwnerTag ~= "" then
            local ov = tonumber(mergedCS[opts.reassertOwnerTag]) or 0
            if (ov % 2) == 0 then mergedCS[opts.reassertOwnerTag] = ov + 1 end
            mergedHB[opts.reassertOwnerTag] = nowEp
        end
    end
    out.combatSessions = mergedCS
    out.combatHeartbeats = mergedHB
    out.dirtyCombat = _anyOddCombatSession(mergedCS) and 1 or 0
    out.journalContinuityLost = ((tonumber(baseJ.journalContinuityLost) or 0) == 1 or (tonumber(incomingJ.journalContinuityLost) or 0) == 1) and 1 or 0
    out.manualSaveFallbackUsed = ((tonumber(baseJ.manualSaveFallbackUsed) or 0) == 1 or (tonumber(incomingJ.manualSaveFallbackUsed) or 0) == 1) and 1 or 0
    out.lastIssuedNonce = math.max(tonumber(baseJ.lastIssuedNonce) or 0, tonumber(incomingJ.lastIssuedNonce) or 0)
    if allowRollback ~= true then
        local bSeq = tonumber(baseJ.activeSnapshotSeq) or 0
        local iSeq = tonumber(incomingJ.activeSnapshotSeq) or 0
        if iSeq > bSeq then
            local iTok = (type(incomingJ.committedToken) == "string") and incomingJ.committedToken or ""
            local tRun, tSeq = _parseCheckpointToken(iTok)
            if (iTok ~= "" and tRun == baseJ.runId and tSeq == iSeq)
                or (iTok == "" and (out.journalContinuityLost == 1 or out.manualSaveFallbackUsed == 1)) then
                out.activeSnapshotSeq = iSeq
                out.committedToken = (iTok ~= "") and iTok or nil
                local inPrev = (type(incomingJ.prevCommittedToken) == "string" and incomingJ.prevCommittedToken ~= "") and incomingJ.prevCommittedToken or nil
                local baseTok = (type(baseJ.committedToken) == "string" and baseJ.committedToken ~= "") and baseJ.committedToken or nil
                out.prevCommittedToken = inPrev or baseTok
            end
        elseif iSeq == bSeq then
            local bTok = (type(baseJ.committedToken) == "string") and baseJ.committedToken or ""
            local iTok = (type(incomingJ.committedToken) == "string") and incomingJ.committedToken or ""
            if bTok ~= "" and iTok ~= "" and bTok ~= iTok then
                local _, _, bN = _parseCheckpointToken(bTok)
                local _, _, iN = _parseCheckpointToken(iTok)
                if (iN or 0) > (bN or 0) then
                    out.committedToken = iTok
                    out.prevCommittedToken = (type(incomingJ.prevCommittedToken) == "string" and incomingJ.prevCommittedToken ~= "") and incomingJ.prevCommittedToken or baseJ.prevCommittedToken
                else
                    out.committedToken = bTok
                    out.prevCommittedToken = baseJ.prevCommittedToken
                end
            elseif bTok ~= "" then
                out.committedToken = bTok
                out.prevCommittedToken = baseJ.prevCommittedToken
            elseif iTok ~= "" then
                out.committedToken = iTok
                out.prevCommittedToken = incomingJ.prevCommittedToken
            end
        end
        out.lastChapter = math.max(tonumber(baseJ.lastChapter) or 0, tonumber(incomingJ.lastChapter) or 0)
    end
    out.emittedCampaigns = _newJsonObj(out.emittedCampaigns)
    if type(incomingJ.emittedCampaigns) == "table" then
        for k, v in pairs(incomingJ.emittedCampaigns) do
            if type(k) == "string" and k ~= "" and k:find("%c") == nil and v == true then
                out.emittedCampaigns[k] = true
            end
        end
    end
    out.flushedBatches = _newJsonObj(out.flushedBatches)
    if type(incomingJ.flushedBatches) == "table" then
        for k, v in pairs(incomingJ.flushedBatches) do
            if type(k) == "string" and k ~= "" and k:find("%c") == nil and _isNonNegInt(v) then
                local prev = tonumber(out.flushedBatches[k]) or 0
                out.flushedBatches[k] = math.max(prev, v)
            end
        end
    end
    return out
end

local function _loadRawJournalFile(path, runId)
    if not path then return nil, "read_error", nil end
    local raw = CBRIRN.ReadFile(path)
    if raw ~= nil then
        if type(raw) ~= "string" or raw == "" then
            return nil, "read_error", nil
        end
        local decoded = CBRIRN.DecodeJson(raw)
        if not _validateJournalTable(decoded, runId) then
            return nil, "read_error", nil
        end
        return decoded, "ok", raw
    end
    if not _checkPathMissing(path) then
        return nil, "read_error", nil
    end
    return nil, "missing", nil
end

local function _loadCommittedMirror(runId)
    local path = CBRIRN.GetJournalPath(runId)
    if not path then return nil, "read_error", nil end
    return _loadRawJournalFile(path .. ".committed", runId)
end

-- Returns (journalTable, status, rawBytes) internally; public LoadJournal keeps its 2-value contract.
-- rawBytes == false means the primary journal is missing while .committed recovered a valid state.
local function _loadJournalWithRaw(runId)
    local path = CBRIRN.GetJournalPath(runId)
    if not path then return nil, "read_error", nil end
    local primJ, primSt, primRaw = _loadRawJournalFile(path, runId)
    if primSt == "read_error" then
        return nil, "read_error", nil
    end
    local commJ, commSt = _loadCommittedMirror(runId)
    if primSt == "missing" then
        if commSt == "ok" and type(commJ) == "table" then
            return _cloneJournal(commJ), "ok", false
        end
        if commSt == "read_error" then
            return nil, "read_error", nil
        end
        return nil, "missing", nil
    end
    if commSt == "ok" and type(commJ) == "table" then
        return _mergeJournalStates(commJ, primJ, false, nil), "ok", primRaw
    end
    return primJ, "ok", primRaw
end

local function _isNonceClaimed(runId, n)
    local claimPath = _getNonceClaimPath(runId, n)
    if not claimPath then return true end
    if CBRIRN.ReadFile(claimPath) ~= nil then return true end
    if type(CBRIRN._writeOverride) ~= "function" and CBRIRN._fileExists(claimPath) then
        return true
    end
    return false
end

local function _advancePastClaimedNonces(runId, startN)
    if startN > _MAX_JOURNAL_INT or not _isNonceClaimed(runId, startN) then
        return startN
    end
    local lo = startN
    local step = 1
    while lo + step <= _MAX_JOURNAL_INT and _isNonceClaimed(runId, lo + step) do
        lo = lo + step
        if step > math.floor((_MAX_JOURNAL_INT - lo) / 2) then
            break
        end
        step = step * 2
    end
    local hi = math.min(_MAX_JOURNAL_INT + 1, lo + step)
    while lo + 1 < hi do
        local mid = lo + math.floor((hi - lo) / 2)
        if _isNonceClaimed(runId, mid) then
            lo = mid
        else
            hi = mid
        end
    end
    return hi
end

-- Returns (journalTable, status) where status is "ok", "missing", or "read_error".
-- Always attempts ReadFile FIRST so a faulty existence check can never clobber disk.
function CBRIRN.LoadJournal(runId)
    local decoded, status = _loadJournalWithRaw(runId)
    return decoded, status
end

_refreshJournalFromDisk = function(profile)
    local st = CBRIRN._state
    if type(profile) ~= "table" or not profile.runId or profile.runId == "" then
        return nil, "read_error"
    end
    if (tonumber(profile.ironman) or 0) ~= 1 or not CBRIRN.IsStorageAvailable() then
        return st.journal, "ok"
    end
    local diskJ, diskSt = CBRIRN.LoadJournal(profile.runId)
    if diskSt == "read_error"
        or (diskSt == "missing" and st.hadCommittedJournal and st.hadCommittedJournal[profile.runId]) then
        _enterQuarantine(profile.runId)
        st.storageWritable = false
        _setRetryBackoff()
        return nil, "read_error"
    end
    if diskSt == "ok" and type(diskJ) == "table" then
        if (tonumber(diskJ.ironman) or 0) ~= 1 then
            _enterQuarantine(profile.runId)
            st.storageWritable = false
            _setRetryBackoff()
            return nil, "read_error"
        end
        if (tonumber(diskJ.journalContinuityLost) or 0) == 1 then
            profile.journalContinuityLost = true
        end
        if (tonumber(diskJ.manualSaveFallbackUsed) or 0) == 1 then
            profile.manualSaveFallbackUsed = 1
        end
        st.journal = diskJ
        _refreshForeignCombatWatch(diskJ)
        st.journalQuarantined = false
        st.quarantineRunId = nil
        st.hadCommittedJournal = st.hadCommittedJournal or {}
        st.hadCommittedJournal[profile.runId] = true
        st.persistedDirtyCombat = (tonumber(diskJ.dirtyCombat) or 0) ~= 0 and 1 or 0
        _syncProfileFromCommittedJournal(profile, diskJ)
        return diskJ, "ok"
    end
    return nil, "missing"
end

function CBRIRN.VerifyStorageWritable(profile)
    if not CBRIRN.IsStorageAvailable() then
        CBRIRN._state.storageWritable = false
        return false
    end
    local st = CBRIRN._state
    local root = CBRIRN.GetProfileRoot()
    if not root then
        st.storageWritable = false
        return false
    end
    local s = _sep(root)
    local ironDir = root .. s .. "Ironman"
    if not CBRIRN._ensureDir(ironDir) then
        st.storageWritable = false
        _markJournalWriteFailed()
        _setRetryBackoff()
        return false
    end
    -- Verify writeability against the actual <runId>.json target so a denied journal
    -- file unlocks manual saving even when a separate .write_probe succeeds.
    if type(profile) == "table" and type(profile.runId) == "string" and profile.runId ~= "" then
        if st.journalQuarantined and st.quarantineRunId == profile.runId then
            st.storageWritable = false
            return false
        end
        if not st._inSyncOnLoad and (_hasPendingDeltas(profile.runId, profile) or st.loadedCheckedForRun ~= profile.runId) then
            local synced = CBRIRN.SyncOnLoad(profile)
            if synced == nil then
                st.storageWritable = false
                return false
            end
        end
        if type(st.journal) == "table" and st.journal.runId == profile.runId then
            local diskJ, diskSt = CBRIRN.LoadJournal(profile.runId)
            if diskSt == "read_error"
                or (diskSt == "missing" and st.hadCommittedJournal and st.hadCommittedJournal[profile.runId]) then
                _enterQuarantine(profile.runId)
                st.storageWritable = false
                _markJournalWriteFailed()
                _setRetryBackoff()
                return false
            end
            if diskSt == "ok" and type(diskJ) == "table" then
                st.journal = diskJ
            end
            local probeJ = _cloneJournal(st.journal)
            local okJ = CBRIRN.SaveJournal(probeJ, false, false, nil, true, { probeOnly = true })
            local slotsHealthy = true
            if okJ then
                slotsHealthy = _areAllQuickSaveSlotsHealthy()
                if not slotsHealthy then
                    okJ = false
                    _markJournalWriteFailed()
                    _setRetryBackoff()
                end
            end
            if slotsHealthy and okJ then
                st.saveSlotUnreadable = false
            elseif not slotsHealthy then
                st.saveSlotUnreadable = true
            end
            if okJ and st.journal then
                _syncProfileFromCommittedJournal(profile, st.journal)
            end
            st.storageWritable = (okJ == true and st.saveSlotUnreadable ~= true)
            return st.storageWritable == true
        end
        local _, diskSt = CBRIRN.LoadJournal(profile.runId)
        if diskSt == "read_error"
            or (diskSt == "missing" and st.hadCommittedJournal and st.hadCommittedJournal[profile.runId]) then
            _enterQuarantine(profile.runId)
            st.storageWritable = false
            return false
        end
    end
    local probe = ironDir .. s .. ".write_probe"
    local ok = CBRIRN.WriteFileAtomic(probe, "1")
    if ok then
        _removeFile(probe)
        if _areAllQuickSaveSlotsHealthy() then
            st.saveSlotUnreadable = false
        else
            st.saveSlotUnreadable = true
            ok = false
        end
    else
        _markJournalWriteFailed()
        _setRetryBackoff()
    end
    st.storageWritable = (ok == true and st.saveSlotUnreadable ~= true)
    return st.storageWritable == true
end

function CBRIRN.SaveJournal(journal, isNewCreate, allowRollback, expectPrevSeq, dirAlreadyEnsured, opts)
    if type(journal) ~= "table" or not journal.runId or journal.runId == "" then return false end
    local st = CBRIRN._state
    if st.journalQuarantined and st.quarantineRunId == journal.runId then
        return false
    end
    local root = CBRIRN.GetProfileRoot()
    if not root then
        st.storageWritable = false
        _markJournalWriteFailed()
        _setRetryBackoff()
        return false
    end
    local s = _sep(root)
    if not dirAlreadyEnsured and not CBRIRN._ensureDir(root .. s .. "Ironman") then
        st.storageWritable = false
        _markJournalWriteFailed()
        _setRetryBackoff()
        return false
    end
    local lockOk, lockErr = _acquireRunLock(journal.runId)
    if not lockOk then
        if lockErr == "lock_busy" then
            return false, "lock_busy"
        end
        if isNewCreate == true then
            _enterQuarantine(journal.runId)
        end
        st.storageWritable = false
        _markJournalWriteFailed()
        _setRetryBackoff()
        return false
    end
    local function _saveLocked()
        local curIsNewCreate = (isNewCreate == true)
        local maxAttempts = (expectPrevSeq == nil) and 5 or 1
        local probeOnly = (type(opts) == "table" and opts.probeOnly == true)
        local allocNonce = (type(opts) == "table" and opts.allocateCheckpointNonce == true)
        local minNonceFloor = 0
        for attempt = 1, maxAttempts do
            if allocNonce then
                opts.outPrevSeq = nil
                opts.outNonce = nil
                opts.outPrevToken = nil
                opts.outDiskSeq = nil
            end
            local toWrite = _cloneJournal(journal)
            local expectedPrevRaw = false
            if curIsNewCreate == true then
                local _, preStatus = CBRIRN.LoadJournal(toWrite.runId)
                if preStatus == "ok" then
                    curIsNewCreate = false
                elseif preStatus ~= "missing" then
                    _enterQuarantine(toWrite.runId)
                    st.storageWritable = false
                    _markJournalWriteFailed()
                    _setRetryBackoff()
                    return false
                else
                    expectedPrevRaw = false
                end
            end
            local curDisk, diskStatus, rawBefore = nil, "missing", nil
            if curIsNewCreate ~= true then
                curDisk, diskStatus, rawBefore = _loadJournalWithRaw(toWrite.runId)
                if diskStatus == "read_error"
                    or (diskStatus == "missing" and st.hadCommittedJournal and st.hadCommittedJournal[toWrite.runId]) then
                    _enterQuarantine(toWrite.runId)
                    st.storageWritable = false
                    _markJournalWriteFailed()
                    _setRetryBackoff()
                    return false
                end
                if expectPrevSeq ~= nil then
                    local curDiskSeq = (diskStatus == "ok" and type(curDisk) == "table" and tonumber(curDisk.activeSnapshotSeq)) or 0
                    if curDiskSeq ~= tonumber(expectPrevSeq) then
                        if diskStatus == "ok" and type(curDisk) == "table" then
                            st.journal = curDisk
                        end
                        return false, "seq_conflict"
                    end
                end
                expectedPrevRaw = (diskStatus == "ok" and type(rawBefore) == "string") and rawBefore or false
                if diskStatus == "ok" and type(curDisk) == "table" then
                    if probeOnly then
                        toWrite = _cloneJournal(curDisk)
                    else
                        toWrite = _mergeJournalStates(curDisk, toWrite, allowRollback, opts)
                    end
                end
            end
            local claimedNonce = nil
            local claimedSeq = nil
            if allocNonce then
                local curSeqNow = tonumber(curDisk and curDisk.activeSnapshotSeq) or 0
                local curTokNow = (type(curDisk and curDisk.committedToken) == "string" and curDisk.committedToken ~= "")
                    and curDisk.committedToken or nil
                if opts.requireWorldContinuity == true then
                    local hasAuth = (opts.authorizedJournalSeq ~= nil)
                    local cmpSeq = hasAuth and (tonumber(opts.authorizedJournalSeq) or 0) or (tonumber(opts.loadedWorldSeq) or 0)
                    local cmpTok = hasAuth
                        and ((type(opts.authorizedJournalToken) == "string" and opts.authorizedJournalToken ~= "") and opts.authorizedJournalToken or nil)
                        or ((type(opts.loadedWorldToken) == "string" and opts.loadedWorldToken ~= "") and opts.loadedWorldToken or nil)
                    if cmpSeq < curSeqNow
                        or (curSeqNow > 0 and curTokNow ~= nil and cmpTok ~= nil and cmpTok ~= curTokNow)
                        or (curSeqNow > 0 and curTokNow ~= nil and cmpTok == nil and (hasAuth or opts.importedFromSave == true)) then
                        opts.outDiskSeq = curSeqNow
                        if type(curDisk) == "table" then st.journal = curDisk end
                        return false, "stale_world"
                    end
                end
                local baseSeq = math.max(
                    curSeqNow,
                    tonumber(toWrite.activeSnapshotSeq) or 0,
                    tonumber(opts.profileSeq) or 0
                )
                local candNonce = math.max(
                    tonumber(curDisk and curDisk.lastIssuedNonce) or 0,
                    tonumber(st.tokenNonce) or 0,
                    minNonceFloor - 1
                ) + 1
                candNonce = _advancePastClaimedNonces(toWrite.runId, candNonce)
                local claimOk = false
                for _ = 1, 64 do
                    if candNonce > _MAX_JOURNAL_INT then return false end
                    local claimPath = _getNonceClaimPath(toWrite.runId, candNonce)
                    if not claimPath then return false end
                    if _isNonceClaimed(toWrite.runId, candNonce) then
                        candNonce = _advancePastClaimedNonces(toWrite.runId, candNonce + 1)
                    else
                        local claimPayload = _sessionTag() .. "#" .. tostring(attempt)
                        local cRes = _atomicCreateFileExclusive(claimPath, claimPayload)
                        if cRes == "ok" and CBRIRN.ReadFile(claimPath) == claimPayload then
                            claimOk = true
                            break
                        elseif cRes == "write_failed" then
                            return false
                        else
                            candNonce = _advancePastClaimedNonces(toWrite.runId, candNonce + 1)
                        end
                    end
                end
                if not claimOk or baseSeq >= _MAX_JOURNAL_INT or not _verifyRunLockHeld(toWrite.runId) then
                    minNonceFloor = math.max(minNonceFloor, candNonce + 1)
                    if not _verifyRunLockHeld(toWrite.runId) then
                        local reOk, reErr = _acquireRunLock(toWrite.runId)
                        if not reOk then return false, reErr end
                    end
                    if attempt >= maxAttempts then
                        return false, "lock_busy"
                    end
                else
                    claimedNonce = candNonce
                    claimedSeq = baseSeq
                    toWrite.lastIssuedNonce = math.max(tonumber(toWrite.lastIssuedNonce) or 0, candNonce)
                end
            end
            if not allocNonce or claimedNonce ~= nil then
                local path = CBRIRN.GetJournalPath(toWrite.runId)
                toWrite.updatedAt = _nowEpoch()
                if not _validateJournalTable(toWrite, toWrite.runId) then
                    st.storageWritable = false
                    _markJournalWriteFailed()
                    _setRetryBackoff()
                    return false
                end
                local allowReplace = (curIsNewCreate ~= true)
                local ok, writeErr = CBRIRN.WriteFileAtomic(path, CBRIRN.EncodeJson(toWrite), allowReplace, expectedPrevRaw)
                if ok then
                    local function _reconcileExpiredLease()
                        -- Lock was lost/expired during WriteFileAtomic (e.g. prolonged stall).
                        -- Burn any nonce we wrote, re-acquire the lock FIRST, then re-read BOTH
                        -- the raw primary journal and .committed mirror under lock before merging.
                        if allocNonce and claimedNonce ~= nil then
                            minNonceFloor = math.max(minNonceFloor, claimedNonce + 1)
                        end
                        local reOk, reErr = _acquireRunLock(toWrite.runId)
                        if not reOk then
                            return false, (reErr == "lock_busy") and "lock_busy" or nil
                        end
                        local primNow, primNowSt, rawPrimNow = _loadRawJournalFile(path, toWrite.runId)
                        if primNowSt ~= "ok" then primNow = nil end
                        local commJ, commSt = _loadCommittedMirror(toWrite.runId)
                        if commSt ~= "ok" then commJ = nil end
                        if allocNonce and claimedNonce ~= nil then
                            minNonceFloor = math.max(
                                minNonceFloor,
                                claimedNonce + 1,
                                (tonumber(commJ and commJ.lastIssuedNonce) or 0) + 1,
                                (tonumber(primNow and primNow.lastIssuedNonce) or 0) + 1
                            )
                        end
                        local expRaw = (primNow and type(rawPrimNow) == "string") and rawPrimNow or false
                        if expectPrevSeq ~= nil then
                            local cSeq = tonumber(commJ and commJ.activeSnapshotSeq) or 0
                            local pSeq = tonumber(primNow and primNow.activeSnapshotSeq) or 0
                            local wSeq = tonumber(toWrite.activeSnapshotSeq) or 0
                            local wTok = (type(toWrite.committedToken) == "string") and toWrite.committedToken or ""
                            local cTok = (type(commJ and commJ.committedToken) == "string") and commJ.committedToken or ""
                            local pTok = (type(primNow and primNow.committedToken) == "string") and primNow.committedToken or ""
                            local superseded = (commJ ~= nil and cSeq ~= tonumber(expectPrevSeq))
                                or (primNow ~= nil and (pSeq > wSeq or (pSeq == wSeq and pTok ~= "" and pTok ~= wTok and pTok ~= cTok)))
                            if not superseded then
                                local rec = _cloneJournal(toWrite)
                                if primNow then
                                    local pClean = _cloneJournal(primNow)
                                    if pSeq == wSeq and pTok == wTok then
                                        rec = _mergeJournalStates(pClean, rec, false, nil)
                                    else
                                        rec = _mergeJournalStates(rec, pClean, false, nil)
                                    end
                                end
                                if commJ then
                                    rec = _mergeJournalStates(commJ, rec, false, nil)
                                end
                                rec.activeSnapshotSeq = wSeq
                                rec.committedToken = toWrite.committedToken
                                rec.lastChapter = math.max(tonumber(rec.lastChapter) or 0, tonumber(toWrite.lastChapter) or 0)
                                local encRec = CBRIRN.EncodeJson(rec)
                                local wRecOk = CBRIRN.WriteFileAtomic(path, encRec, true, expRaw)
                                if wRecOk and _verifyRunLockHeld(toWrite.runId) then
                                    pcall(CBRIRN.WriteFileAtomic, path .. ".committed", encRec, true)
                                    st.journal = rec
                                    _refreshForeignCombatWatch(rec)
                                    st.storageWritable = (st.saveSlotUnreadable ~= true)
                                    st.lastJournalWriteFailTick = nil
                                    st.lastJournalWriteFailEpoch = nil
                                    st.hadCommittedJournal = st.hadCommittedJournal or {}
                                    st.hadCommittedJournal[toWrite.runId] = true
                                    st.persistedDirtyCombat = (tonumber(rec.dirtyCombat) or 0) ~= 0 and 1 or 0
                                    return true
                                end
                                return false, "seq_conflict"
                            end
                            local healBase = commJ or primNow
                            if healBase then
                                local healed = _cloneJournal(healBase)
                                if primNow and healBase ~= primNow and (tonumber(primNow.activeSnapshotSeq) or 0) >= (tonumber(healed.activeSnapshotSeq) or 0)
                                    and (type(primNow.committedToken) ~= "string" or primNow.committedToken ~= wTok) then
                                    healed = _mergeJournalStates(healed, primNow, false, nil)
                                end
                                -- Only carry non-checkpoint counters/batches/combat/emittedCampaigns from journal (never its rejected seq/token/chapter).
                                local deltaOnly = _cloneJournal(healed)
                                deltaOnly.deaths = journal.deaths
                                deltaOnly.emergencyReloads = journal.emergencyReloads
                                deltaOnly.consoleInterventions = journal.consoleInterventions
                                deltaOnly.combatSessions = journal.combatSessions
                                deltaOnly.emittedCampaigns = journal.emittedCampaigns
                                deltaOnly.flushedBatches = journal.flushedBatches
                                deltaOnly.lastIssuedNonce = math.max(tonumber(healed.lastIssuedNonce) or 0, tonumber(toWrite.lastIssuedNonce) or 0)
                                healed = _mergeJournalStates(healed, deltaOnly, false, opts)
                                local encHeal = CBRIRN.EncodeJson(healed)
                                if CBRIRN.WriteFileAtomic(path, encHeal, true, expRaw) and _verifyRunLockHeld(toWrite.runId) then
                                    pcall(CBRIRN.WriteFileAtomic, path .. ".committed", encHeal, true)
                                    st.journal = healed
                                    _refreshForeignCombatWatch(healed)
                                end
                            end
                            return false, "seq_conflict"
                        end
                        local authBase = commJ or primNow
                        if commJ and primNow then
                            local cSeq = tonumber(commJ.activeSnapshotSeq) or 0
                            local pSeq = tonumber(primNow.activeSnapshotSeq) or 0
                            if pSeq > cSeq and primNow.committedToken ~= toWrite.committedToken then
                                authBase = _mergeJournalStates(primNow, commJ, false, nil)
                            else
                                authBase = _mergeJournalStates(commJ, primNow, false, nil)
                            end
                        end
                        if authBase then
                            -- Use the original caller `journal` deltas against `authBase` so stale counters/batches never double-count or drop.
                            local reconciled = _mergeJournalStates(authBase, journal, allowRollback, opts)
                            if allocNonce and claimedNonce ~= nil then
                                reconciled.lastIssuedNonce = math.max(tonumber(reconciled.lastIssuedNonce) or 0, claimedNonce)
                            end
                            local encRec = CBRIRN.EncodeJson(reconciled)
                            local wRecOk = CBRIRN.WriteFileAtomic(path, encRec, true, expRaw)
                            if wRecOk and _verifyRunLockHeld(toWrite.runId) then
                                pcall(CBRIRN.WriteFileAtomic, path .. ".committed", encRec, true)
                                st.journal = reconciled
                                _refreshForeignCombatWatch(reconciled)
                                if not allocNonce then
                                    st.storageWritable = (st.saveSlotUnreadable ~= true)
                                    st.lastJournalWriteFailTick = nil
                                    st.lastJournalWriteFailEpoch = nil
                                    st.hadCommittedJournal = st.hadCommittedJournal or {}
                                    st.hadCommittedJournal[toWrite.runId] = true
                                    st.persistedDirtyCombat = (tonumber(reconciled.dirtyCombat) or 0) ~= 0 and 1 or 0
                                    return true
                                end
                            end
                        end
                        if attempt >= maxAttempts then
                            return false, "lock_busy"
                        end
                        return nil, "retry"
                    end
                    if not _verifyRunLockHeld(toWrite.runId) then
                        local recRes, recErr = _reconcileExpiredLease()
                        if recRes == true then
                            return true
                        elseif recRes == false then
                            return false, recErr
                        end
                    else
                        local commNow, commNowSt = _loadCommittedMirror(toWrite.runId)
                        local commWrite = toWrite
                        if commNowSt == "ok" and type(commNow) == "table" then
                            commWrite = _mergeJournalStates(commNow, toWrite, allowRollback, nil)
                        end
                        if not _verifyRunLockHeld(toWrite.runId) then
                            local recRes, recErr = _reconcileExpiredLease()
                            if recRes == true then
                                return true
                            elseif recRes == false then
                                return false, recErr
                            end
                        else
                            local encoded = CBRIRN.EncodeJson(commWrite)
                            pcall(CBRIRN.WriteFileAtomic, path .. ".committed", encoded, true)
                            if allocNonce then
                                opts.outPrevSeq = claimedSeq
                                opts.outNonce = claimedNonce
                                opts.outPrevToken = curTokNow
                            end
                            st.journal = commWrite
                            _refreshForeignCombatWatch(commWrite)
                            st.storageWritable = (st.saveSlotUnreadable ~= true)
                            st.lastJournalWriteFailTick = nil
                            st.lastJournalWriteFailEpoch = nil
                            st.hadCommittedJournal = st.hadCommittedJournal or {}
                            st.hadCommittedJournal[toWrite.runId] = true
                            st.persistedDirtyCombat = (tonumber(commWrite.dirtyCombat) or 0) ~= 0 and 1 or 0
                            return true
                        end
                    end
                elseif writeErr == "cas_conflict" then
                    local latestJ, latestSt = CBRIRN.LoadJournal(toWrite.runId)
                    if latestSt == "ok" and type(latestJ) == "table" then
                        st.journal = latestJ
                        _refreshForeignCombatWatch(latestJ)
                        if curIsNewCreate == true then
                            curIsNewCreate = false
                        end
                    elseif curIsNewCreate == true then
                        _enterQuarantine(toWrite.runId)
                        st.storageWritable = false
                        _markJournalWriteFailed()
                        _setRetryBackoff()
                        return false
                    end
                    if expectPrevSeq ~= nil then
                        return false, "seq_conflict"
                    end
                    if attempt < maxAttempts then
                        -- Retry monotonic merge against latest disk snapshot.
                    else
                        return false, "cas_conflict"
                    end
                elseif curIsNewCreate == true then
                    _enterQuarantine(toWrite.runId)
                    st.storageWritable = false
                    _markJournalWriteFailed()
                    _setRetryBackoff()
                    return false
                else
                    st.storageWritable = false
                    _markJournalWriteFailed()
                    _setRetryBackoff()
                    return false
                end
            end
        end
        return false
    end
    local okCall, r1, r2 = pcall(_saveLocked)
    _releaseRunLock(journal.runId)
    if not okCall then
        st.storageWritable = false
        _markJournalWriteFailed()
        _setRetryBackoff()
        return false
    end
    return r1, r2
end

local function _readRunMarker(dirPath)
    if not dirPath or dirPath == "" then return nil end
    local raw = CBRIRN.ReadFile(dirPath .. _sep(dirPath) .. CBRIRN.RUN_MARKER_FILE)
    if type(raw) ~= "string" then return nil end
    return (raw:gsub("^%s+", ""):gsub("%s+$", ""))
end

local function _writeRunMarker(dirPath, runId)
    if not dirPath or not runId or runId == "" then return false end
    return CBRIRN.WriteFileAtomic(dirPath .. _sep(dirPath) .. CBRIRN.RUN_MARKER_FILE, tostring(runId))
end

local function _hashBytes(data)
    -- Exact in IEEE-754 double arithmetic (4294967295 * 65599 + 255 < 2^53).
    local h = 2166136261
    local len = #data
    for i = 1, len do
        h = (h * 65599 + string.byte(data, i)) % 4294967296
    end
    return h
end

local function _getFileMeta(path)
    if type(CBRIRN._fileMetaOverride) == "function" then
        local ok, m = pcall(CBRIRN._fileMetaOverride, path)
        if ok and type(m) == "table" then return m end
        return nil
    end
    local w = _getWin32()
    if w and _isWindowsPath(path) then
        local ok, meta, mtime = pcall(w.getFileMeta, path)
        if ok and meta then return meta, mtime end
    end
    return nil
end

local function _saveDirMeta(dirPath)
    local s = _sep(dirPath)
    local gM = _getFileMeta(dirPath .. s .. "BALDUR.GAM") or _getFileMeta(dirPath .. s .. "BALDUR.gam")
    local sM = _getFileMeta(dirPath .. s .. "BALDUR.SAV") or _getFileMeta(dirPath .. s .. "BALDUR.sav")
    if gM and sM then
        return gM .. "|" .. sM
    end
    return nil
end

local function _saveDirMtime(dirPath)
    if type(CBRIRN._saveMtimeOverride) == "function" then
        local ok, t = pcall(CBRIRN._saveMtimeOverride, dirPath)
        if ok and type(t) == "number" then return t end
    end
    local s = _sep(dirPath)
    local _, t = _getFileMeta(dirPath .. s .. "BALDUR.GAM")
    if not t then _, t = _getFileMeta(dirPath .. s .. "BALDUR.gam") end
    return tonumber(t) or 0
end

_inspectSlotBaseline = function(dirPath)
    if not dirPath or dirPath == "" then return { raw = nil, parts = nil, ok = true } end
    if type(CBRIRN._saveSignatureOverride) == "function" then
        local sig = CBRIRN._saveSignatureOverride(dirPath)
        if sig == nil then return { raw = nil, parts = nil, ok = true } end
        local s = tostring(sig)
        return { raw = { gam = s, sav = s }, parts = { gam = s, sav = s }, ok = true }
    end
    if type(CBRIRN._readOverride) ~= "function" and (type(io) ~= "table" or type(io.open) ~= "function") then
        return { raw = nil, parts = nil, ok = true }
    end
    local gamData, gamOk = _readGamBytes(dirPath)
    if not gamOk then
        return { raw = nil, parts = nil, ok = false }
    end
    local savData, savOk = _readSavBytes(dirPath)
    if not savOk then
        return { raw = nil, parts = nil, ok = false }
    end
    local gamHash = gamData and string.format("%d:%.0f", #gamData, _hashBytes(gamData)) or nil
    local savHash = savData and string.format("%d:%.0f", #savData, _hashBytes(savData)) or nil
    local raw = (gamHash ~= nil or savHash ~= nil) and { gam = gamHash, sav = savHash } or nil
    local parts = (gamData and savData and CBRIRN._validateGamBytes(gamData) and CBRIRN._validateSavBytes(savData))
        and { gam = gamHash, sav = savHash } or nil
    return { raw = raw, parts = parts, ok = true }
end

local function _saveFileSignatureParts(dirPath)
    if not dirPath or dirPath == "" then return nil end
    if type(CBRIRN._saveSignatureOverride) == "function" then
        local sig = CBRIRN._saveSignatureOverride(dirPath)
        if sig == nil then return nil end
        return { gam = sig, sav = sig, gamBytes = nil }
    end
    local gamData, gOk = _readGamBytes(dirPath)
    if not gOk or type(gamData) ~= "string" or not CBRIRN._validateGamBytes(gamData) then return nil end
    local savData, sOk = _readSavBytes(dirPath)
    if not sOk or type(savData) ~= "string" or not CBRIRN._validateSavBytes(savData) then return nil end
    return {
        gam = string.format("%d:%.0f", #gamData, _hashBytes(gamData)),
        sav = string.format("%d:%.0f", #savData, _hashBytes(savData)),
        gamBytes = gamData,
    }
end

local function _isMultiplayerSession()
    local ok, mp = pcall(function()
        if _G.e and type(_G.e.IsMultiplayer) == "function" then
            return _G.e:IsMultiplayer()
        end
        return false
    end)
    return ok and (mp == true or mp == 1)
end

local function _listSaveSubdirs(saveDir)
    if type(CBRIRN._listDirOverride) == "function" then
        local ok, res = pcall(CBRIRN._listDirOverride, saveDir)
        if ok and type(res) == "table" then return res, true end
        return {}, true
    end
    if type(CBRIRN._dirExistsOverride) == "function" or type(CBRIRN._saveSignatureOverride) == "function" then
        return {}, false
    end
    local w = _getWin32()
    if w and _isWindowsPath(saveDir) then
        local okRun, entries, okList = pcall(w.listDir, saveDir, true)
        if okRun and okList and type(entries) == "table" then
            local out = {}
            for _, ent in ipairs(entries) do
                if type(ent) == "table" and type(ent.name) == "string" and ent.name ~= "" then
                    out[#out + 1] = ent.name
                end
            end
            return out, true
        end
    end
    return {}, false
end

local function _collectSaveCandidates(includeAuto)
    local root = CBRIRN.GetProfileRoot()
    if not root then return {}, false end
    local s = _sep(root)
    local folders = _isMultiplayerSession() and { "mpsave", "save" } or { "save", "mpsave" }
    local out, seen = {}, {}
    local allListedOk = true
    local function add(path)
        if not seen[path] then
            seen[path] = true
            out[#out + 1] = path
        end
    end
    for _, folder in ipairs(folders) do
        local saveDir = root .. s .. folder
        local prefix = saveDir .. s
        local entries, listedOk = _listSaveSubdirs(saveDir)
        if not listedOk then allListedOk = false end
        for _, entry in ipairs(entries) do
            local lower = entry:lower()
            local isQS = entry:match("^%d+%-+[Qq][Uu][Ii][Cc][Kk]%-[Ss][Aa][Vv][Ee]") ~= nil
            local isAS = includeAuto and (entry:match("^%d+%-+[Aa][Uu][Tt][Oo]%-[Ss][Aa][Vv][Ee]") ~= nil)
            if isQS or isAS or lower:find("quick-save", 1, true) or (includeAuto and lower:find("auto-save", 1, true)) then
                add(prefix .. entry)
            end
        end
        -- Only fall back to hardcoded slot names when dynamic directory enumeration was unavailable.
        if not listedOk then
            for _, idx in ipairs({ "000000001", "000000000" }) do
                for _, dash in ipairs({ "--", "-" }) do
                    for _, suf in ipairs({ "", "-2", "-3", "-4", "-5" }) do
                        add(prefix .. idx .. dash .. "Quick-Save" .. suf)
                    end
                    if includeAuto then
                        add(prefix .. idx .. dash .. "Auto-Save")
                    end
                end
            end
        end
    end
    return out, allListedOk
end

_quickSaveCandidateDirs = function()
    return _collectSaveCandidates(false)
end

local function _activeSaveCandidateDirs()
    return _collectSaveCandidates(true)
end

function CBRIRN.GetQuickSaveDir()
    local candidates = _quickSaveCandidateDirs()
    for _, c in ipairs(candidates) do
        if CBRIRN._dirExists(c) then return c end
    end
    return candidates[1]
end

-- Returns an active save directory only when it demonstrably belongs to runId.
function CBRIRN.GetOwnedActiveSaveDir(runId)
    if not runId or runId == "" then return nil end
    for _, c in ipairs(_activeSaveCandidateDirs()) do
        if CBRIRN._dirExists(c) and _readRunMarker(c) == runId then
            return c
        end
    end
    return nil
end

local function _createChapterBackupInternal(runId, chapter, srcDir, requireSrcMarker)
    chapter = tonumber(chapter) or 0
    if chapter <= 0 or not runId or runId == "" then return false end
    if not srcDir or not CBRIRN._dirExists(srcDir) then return false end
    if requireSrcMarker and _readRunMarker(srcDir) ~= runId then return false end
    local backupRoot = CBRIRN.GetRunBackupRoot(runId)
    if not backupRoot then return false end
    if not CBRIRN._ensureDir(backupRoot) then return false end
    local s = _sep(backupRoot)
    local dst = string.format("%s%schapter-%02d", backupRoot, s, chapter)
    if not CBRIRN._copyDirStaged(srcDir, dst) then return false end
    _writeRunMarker(dst, runId)
    return true
end

function CBRIRN.CreateChapterBackup(runId, chapter, srcDir)
    return _createChapterBackupInternal(runId, chapter, srcDir, true)
end

-- 3-phase non-destructive rotation:
--   1) Stage srcDir -> interval-cur.staging (leaves cur & prev untouched on failure)
--   2) Rotate cur -> prev via interval-prev.old (rolls back prev on failure)
--   3) Swap staging -> cur (rolls back BOTH cur and prev on failure)
local function _rotateIntervalBackupInternal(runId, srcDir, requireSrcMarker)
    if not runId or runId == "" then return false end
    if not srcDir or not CBRIRN._dirExists(srcDir) then return false end
    if requireSrcMarker and _readRunMarker(srcDir) ~= runId then return false end
    local backupRoot = CBRIRN.GetRunBackupRoot(runId)
    if not backupRoot then return false end
    if not CBRIRN._ensureDir(backupRoot) then return false end
    local s = _sep(backupRoot)
    local opTag = _sessionTag()
    local cur = backupRoot .. s .. "interval-cur"
    local prev = backupRoot .. s .. "interval-prev"
    local staging = cur .. "." .. opTag .. ".staging"
    local prevOld = prev .. "." .. opTag .. ".old"

    if type(CBRIRN._copyDirOverride) == "function" and type(CBRIRN._moveDirOverride) ~= "function" then
        local hadCur = CBRIRN._dirExists(cur)
        if hadCur then
            if not CBRIRN._copyDirOverride(cur, prev) then return false end
        end
        return CBRIRN._copyDirOverride(srcDir, cur) == true
    end

    _removeDir(staging)
    if not CBRIRN._ensureDir(staging) then return false end
    if not CBRIRN._copyDir(srcDir, staging) then
        _removeDir(staging)
        return false
    end
    if not _writeRunMarker(staging, runId) then
        _removeDir(staging)
        return false
    end

    local hadCur = CBRIRN._dirExists(cur)
    local hadPrev = CBRIRN._dirExists(prev)
    local movedPrevOld = false
    if hadCur then
        if hadPrev then
            _removeDir(prevOld)
            if not _moveDir(prev, prevOld) then
                _removeDir(staging)
                return false
            end
            movedPrevOld = true
        end
        if not _moveDir(cur, prev) then
            if movedPrevOld then _moveDir(prevOld, prev) end
            _removeDir(staging)
            return false
        end
    end
    if not _moveDir(staging, cur) then
        if hadCur then _moveDir(prev, cur) end
        if movedPrevOld then _moveDir(prevOld, prev) end
        _removeDir(staging)
        return false
    end
    if movedPrevOld then _removeDir(prevOld) end
    return true
end

function CBRIRN.RotateIntervalBackup(runId, srcDir)
    return _rotateIntervalBackupInternal(runId, srcDir, true)
end

local function _ensureJournal(profile, createIfMissing)
    if type(profile) ~= "table" or not profile.runId or profile.runId == "" then return nil end
    local st = CBRIRN._state
    if (tonumber(profile.ironman) or 0) ~= 1 then
        if st.journal and st.journal.runId == profile.runId then return st.journal end
        local mem = {
            schema = 2,
            runId = profile.runId,
            ironman = 0,
            deaths = tonumber(profile.deaths) or 0,
            emergencyReloads = tonumber(profile.emergencyReloads) or 0,
            consoleInterventions = tonumber(profile.consoleInterventions) or 0,
            activeSnapshotSeq = tonumber(profile.activeSnapshotSeq) or 0,
            lastIssuedNonce = 0,
            committedToken = nil,
            dirtyCombat = 0,
            lastChapter = 0,
            emittedCampaigns = _newJsonObj(type(profile.emittedCampaigns) == "table" and profile.emittedCampaigns or nil),
            flushedBatches = _newJsonObj(),
            updatedAt = _nowEpoch(),
        }
        st.journal = mem
        return mem
    end
    if st.journalQuarantined and st.quarantineRunId == profile.runId then
        return nil
    end
    local diskJ, diskSt = _refreshJournalFromDisk(profile)
    if diskSt == "ok" and type(diskJ) == "table" then
        return diskJ
    end
    if diskSt == "read_error" then
        return nil
    end
    local base = _ensureCommittedBase(profile)
    local effD, effR, effC = _effectiveDeltas(profile.runId, profile, nil)
    local initSeq = math.max(tonumber(profile._loadedWorldSeq) or 0, tonumber(profile.activeSnapshotSeq) or 0)
    local hasImportedEvidence = (profile._importedFromSave == true)
        or (initSeq > 0)
        or ((tonumber(profile.stagedSnapshotSeq) or 0) > 0)
        or (type(profile.committedCheckpointToken) == "string" and profile.committedCheckpointToken ~= "")
        or (type(profile.stagedCheckpointToken) == "string" and profile.stagedCheckpointToken ~= "")
        or ((tonumber(profile.deaths) or 0) > 0)
        or ((tonumber(profile.emergencyReloads) or 0) > 0)
        or ((tonumber(profile.consoleInterventions) or 0) > 0)
        or (profile.journalContinuityLost == true)
        or ((tonumber(profile.manualSaveFallbackUsed) or 0) ~= 0)
    local continuityLost = (profile._freshNewRun ~= true) and hasImportedEvidence
    if continuityLost then
        profile.journalContinuityLost = true
    end
    local j = {
        schema = 2,
        runId = profile.runId,
        ironman = profile.ironman == 1 and 1 or 0,
        deaths = math.min(_MAX_JOURNAL_INT, base.deaths + effD),
        emergencyReloads = math.min(_MAX_JOURNAL_INT, base.emergencyReloads + effR),
        consoleInterventions = math.min(_MAX_JOURNAL_INT, base.consoleInterventions + effC),
        activeSnapshotSeq = initSeq,
        lastIssuedNonce = 0,
        committedToken = nil,
        dirtyCombat = 0,
        combatSessions = _newJsonObj(),
        combatHeartbeats = _newJsonObj(),
        journalContinuityLost = continuityLost and 1 or 0,
        manualSaveFallbackUsed = ((tonumber(profile.manualSaveFallbackUsed) or 0) ~= 0) and 1 or 0,
        lastChapter = 0,
        emittedCampaigns = _newJsonObj(),
        flushedBatches = _newJsonObj(),
        updatedAt = _nowEpoch(),
    }
    _recordFlushedBatches(j, profile.runId, profile)
    st.persistedDirtyCombat = 0
    if createIfMissing ~= false then
        if not CBRIRN.SaveJournal(j, true) then
            return nil
        end
        CBRIRN._quarantineDeltas[profile.runId] = nil
        profile._irnBatches = nil
        profile._irnUncommitted = nil
        _syncProfileFromCommittedJournal(profile, st.journal)
    else
        st.journal = j
    end
    return st.journal
end

local function _isAllowedBackupLeafForRole(leaf, role, chDstLeaf)
    if type(leaf) ~= "string" or leaf == "" then return false end
    if leaf:find("[/\\:]") ~= nil or leaf:find("%c") ~= nil or leaf:find("..", 1, true) ~= nil then
        return false
    end
    if role == "curOld" then
        return leaf:match("^interval%-cur%.[A-Za-z0-9_%-]+%.old$") ~= nil
    elseif role == "prevOld" then
        return leaf:match("^interval%-prev%.[A-Za-z0-9_%-]+%.old$") ~= nil
    elseif role == "curStaging" then
        return leaf:match("^interval%-cur%.[A-Za-z0-9_%-]+%.staging$") ~= nil
    elseif role == "prevStaging" then
        return leaf:match("^interval%-prev%.[A-Za-z0-9_%-]+%.staging$") ~= nil
    elseif role == "chDst" then
        return leaf:match("^chapter%-%d%d+$") ~= nil
    elseif role == "chOld" or role == "chStaging" then
        if type(chDstLeaf) ~= "string" or chDstLeaf:match("^chapter%-%d%d+$") == nil then
            return false
        end
        local esc = chDstLeaf:gsub("(%W)", "%%%1")
        local suffix = (role == "chOld") and "old" or "staging"
        return leaf:match("^" .. esc .. "%.[A-Za-z0-9_%-]+%." .. suffix .. "$") ~= nil
    end
    return false
end

local function _resolveSafeBackupChild(broot, leaf, role, chDstLeaf)
    if type(broot) ~= "string" or broot == "" then return nil, false end
    if leaf == nil or leaf == "" then return nil, true end
    if not _isAllowedBackupLeafForRole(leaf, role, chDstLeaf) then return nil, false end
    local s = _sep(broot)
    return broot .. s .. leaf, true
end

local function _readDirHighestToken(dirPath, runId)
    local g = _readGamBytes(dirPath)
    if type(g) ~= "string" or g == "" then return nil, nil end
    local escRun = tostring(runId):gsub("(%W)", "%%%1")
    local bestTok, bestSeq, bestNonce = nil, -1, -1
    local prevTok, prevSeq, prevNonce = nil, -1, -1
    for seqS, nonceS in g:gmatch("<CEBGTOK:" .. escRun .. "#(%d+)#(%d+)>") do
        local sq, nn = tonumber(seqS) or 0, tonumber(nonceS) or 0
        local ft = "<CEBGTOK:" .. tostring(runId) .. "#" .. seqS .. "#" .. nonceS .. ">"
        if sq > bestSeq or (sq == bestSeq and nn > bestNonce) then
            if bestTok ~= nil and bestTok ~= ft then
                prevTok, prevSeq, prevNonce = bestTok, bestSeq, bestNonce
            end
            bestTok, bestSeq, bestNonce = ft, sq, nn
        elseif ft ~= bestTok and (sq > prevSeq or (sq == prevSeq and nn > prevNonce)) then
            prevTok, prevSeq, prevNonce = ft, sq, nn
        end
    end
    return bestTok, prevTok
end

_dirState = function(dirPath)
    if not dirPath or dirPath == "" then return "missing", nil end
    local physExists = nil
    if type(CBRIRN._dirExistsOverride) == "function" then
        physExists = (CBRIRN._dirExistsOverride(dirPath) == true)
    elseif type(CBRIRN._readOverride) ~= "function" and _isWindowsPath(dirPath) then
        local w = _getWin32()
        if w then
            local okAttr, attr, err = pcall(w.attrOf, dirPath)
            if okAttr then
                if attr ~= nil then
                    physExists = true
                elseif err == 2 or err == 3 then
                    physExists = false
                else
                    return "read_error", nil
                end
            end
        end
    end
    if physExists == false then return "missing", nil end
    local mp = dirPath .. _sep(dirPath) .. ".inprog_restore"
    local _, mpSt = CBRIRN.ReadFileChecked(mp)
    if mpSt == "read_error" then return "read_error", nil end
    if mpSt == "ok" then return "present_invalid", nil end
    local g, gOk = _readGamBytes(dirPath)
    if not gOk then return "read_error", nil end
    local sv, sOk = _readSavBytes(dirPath)
    if not sOk then return "read_error", nil end
    if g == nil and sv == nil then
        if physExists == true then return "present_invalid", nil end
        return "missing", nil
    end
    if type(g) == "string" and type(sv) == "string"
        and CBRIRN._validateGamBytes(g) and CBRIRN._validateSavBytes(sv) then
        return "valid", g
    end
    return "present_invalid", nil
end

local function _reconcileBackupRotationLocked(runId, diskJ)
    local broot = CBRIRN.GetRunBackupRoot(runId)
    if not broot then return true end
    local txnPath = broot .. _sep(broot) .. ".rot_txn.json"
    local raw, txnSt = CBRIRN.ReadFileChecked(txnPath)
    if txnSt == "missing" then return true end
    if txnSt ~= "ok" then return false end
    local txn = CBRIRN.DecodeJson(raw)
    if type(txn) ~= "table" or txn.runId ~= runId then
        return false
    end
    local s = _sep(broot)
    local cur = broot .. s .. "interval-cur"
    local prev = broot .. s .. "interval-prev"
    local curOld, ok1 = _resolveSafeBackupChild(broot, txn.curOld, "curOld")
    local prevOld, ok2 = _resolveSafeBackupChild(broot, txn.prevOld, "prevOld")
    local chDst, ok3 = _resolveSafeBackupChild(broot, txn.chDst, "chDst")
    local chOld, ok4 = _resolveSafeBackupChild(broot, txn.chOld, "chOld", txn.chDst)
    local curStaging, ok5 = _resolveSafeBackupChild(broot, txn.curStaging, "curStaging")
    local prevStaging, ok6 = _resolveSafeBackupChild(broot, txn.prevStaging, "prevStaging")
    local chStaging, ok7 = _resolveSafeBackupChild(broot, txn.chStaging, "chStaging", txn.chDst)
    if not (ok1 and ok2 and ok3 and ok4 and ok5 and ok6 and ok7) then
        -- Reject any transaction carrying absolute, parent-traversing, or wrong-role directory names (P1-04).
        return false
    end
    if (chOld ~= nil or chStaging ~= nil) and chDst == nil then
        return false
    end
    local pendTok = (type(txn.pendingToken) == "string" and txn.pendingToken ~= "") and txn.pendingToken or nil
    local prevAllowedTok = (type(txn.prevAllowedToken) == "string" and txn.prevAllowedToken ~= "") and txn.prevAllowedToken or nil
    local jTok = (type(diskJ and diskJ.committedToken) == "string" and diskJ.committedToken ~= "") and diskJ.committedToken or nil
    local committed = (pendTok ~= nil and jTok == pendTok and (tonumber(diskJ and diskJ.activeSnapshotSeq) or 0) >= (tonumber(txn.pendingSeq) or 1))
    -- Distinguish read failures and invalid directories from confirmed absence or valid token mismatch (P1-02).
    local function _dirMatchesTok(dirPath, tok, prevTok)
        if not dirPath or not tok then return "mismatch" end
        local ds, g = _dirState(dirPath)
        if ds == "missing" then return "missing" end
        if ds == "present_invalid" then return "present_invalid" end
        if ds ~= "valid" or type(g) ~= "string" then
            return "read_error"
        end
        if _hasCleanExpectedToken(g, nil, tok, prevTok) then
            return "match"
        end
        return "mismatch"
    end
    local allClean = true
    local function _rmChecked(dirPath)
        if not dirPath then return end
        if _dirState(dirPath) == "missing" then return end
        if not _removeDir(dirPath) or _dirState(dirPath) ~= "missing" then
            allClean = false
        end
    end
    if committed then
        local curDs = _dirState(cur)
        if curDs == "missing" and curStaging then
            local ms = _dirMatchesTok(curStaging, pendTok, prevAllowedTok)
            if ms == "match" then
                if not _moveDir(curStaging, cur) then allClean = false end
                curDs = _dirState(cur)
            elseif ms == "read_error" then
                allClean = false
            end
        end
        if curDs ~= "valid" then allClean = false end
        if chDst then
            local chDs = _dirState(chDst)
            if chDs == "missing" and chStaging then
                local mcs = _dirMatchesTok(chStaging, pendTok, prevAllowedTok)
                if mcs == "match" then
                    if not _moveDir(chStaging, chDst) then allClean = false end
                    chDs = _dirState(chDst)
                elseif mcs == "read_error" then
                    allClean = false
                end
            end
            if chDs ~= "valid" then allClean = false end
        end
        if allClean then
            _rmChecked(curOld)
            _rmChecked(prevOld)
            _rmChecked(chOld)
            _rmChecked(curStaging)
            _rmChecked(prevStaging)
            _rmChecked(chStaging)
        end
    else
        local origCurTok = (type(txn.origCurToken) == "string" and txn.origCurToken ~= "") and txn.origCurToken or nil
        local origCurPrevTok = (type(txn.origCurPrevToken) == "string" and txn.origCurPrevToken ~= "") and txn.origCurPrevToken or nil
        local origPrevTok = (type(txn.origPrevToken) == "string" and txn.origPrevToken ~= "") and txn.origPrevToken or nil
        local origPrevPrevTok = (type(txn.origPrevPrevToken) == "string" and txn.origPrevPrevToken ~= "") and txn.origPrevPrevToken or nil

        -- Step 1: restore interval-cur first if missing, incomplete (.inprog_restore), or holding the uncommitted checkpoint.
        local curOldDs = curOld and _dirState(curOld) or "missing"
        local curWasValid
        if txn.curWasValid ~= nil then
            curWasValid = (txn.curWasValid == true)
        elseif txn.curWasCommitted ~= nil then
            curWasValid = (txn.curWasCommitted == true)
        else
            curWasValid = (origCurTok ~= nil or curOldDs == "valid")
        end
        if txn.hadCur ~= false and not curWasValid then
            local curDs = _dirState(cur)
            if curDs == "read_error" then
                allClean = false
            elseif curDs == "present_invalid" then
                _rmChecked(cur)
            elseif curDs == "valid" and pendTok ~= nil then
                local cs = _dirMatchesTok(cur, pendTok, prevAllowedTok)
                if cs == "read_error" then
                    allClean = false
                elseif cs == "match" or cs == "present_invalid" then
                    _rmChecked(cur)
                end
            end
            if curOldDs == "read_error" then
                allClean = false
            elseif curOldDs ~= "missing" then
                _rmChecked(curOld)
            end
        elseif curOldDs == "read_error" or curOldDs == "present_invalid" then
            allClean = false
        elseif curOldDs == "valid" then
            local curDs = _dirState(cur)
            local curState = (pendTok ~= nil and curDs == "valid") and _dirMatchesTok(cur, pendTok, prevAllowedTok)
                or (curDs == "missing" and "missing" or (curDs == "present_invalid" and "present_invalid" or (curDs == "valid" and "mismatch" or "read_error")))
            if curState == "read_error" then
                allClean = false
            elseif curState == "missing" or curState == "match" or curState == "present_invalid" then
                if curState == "match" or curState == "present_invalid" then
                    if not _removeDir(cur) or _dirState(cur) ~= "missing" then allClean = false end
                end
                if _dirState(cur) == "missing" then
                    if not _moveDir(curOld, cur) then allClean = false end
                end
            end
            local postCurDs = _dirState(cur)
            local postCur = (pendTok ~= nil) and _dirMatchesTok(cur, pendTok, prevAllowedTok)
                or (postCurDs == "valid" and "mismatch" or (postCurDs == "missing" and "missing" or "read_error"))
            if postCurDs == "valid" and postCur == "mismatch" then
                _rmChecked(curOld)
            else
                allClean = false
            end
        elseif txn.hadCur == false and pendTok ~= nil then
            local cs = _dirMatchesTok(cur, pendTok, prevAllowedTok)
            if cs == "match" or cs == "present_invalid" then
                _rmChecked(cur)
            elseif cs == "read_error" then
                allClean = false
            end
        elseif txn.hadCur ~= false then
            local curDs = _dirState(cur)
            if curDs ~= "valid" then
                allClean = false
            elseif pendTok ~= nil and _dirMatchesTok(cur, pendTok, prevAllowedTok) ~= "mismatch" then
                allClean = false
            end
        end

        -- Step 2: restore interval-prev even when the interrupted rotation already shifted origCurTok into prev.
        local prevOldDs = prevOld and _dirState(prevOld) or "missing"
        local prevWasValid
        if txn.prevWasValid ~= nil then
            prevWasValid = (txn.prevWasValid == true)
        else
            prevWasValid = (origPrevTok ~= nil or prevOldDs == "valid")
        end
        if txn.hadPrev == true and not prevWasValid then
            local prevDs = _dirState(prev)
            if prevDs == "read_error" then
                allClean = false
            elseif prevDs == "present_invalid" then
                _rmChecked(prev)
            elseif prevDs == "valid" and origCurTok ~= nil then
                local ps = _dirMatchesTok(prev, origCurTok, origCurPrevTok)
                local cs = _dirMatchesTok(cur, origCurTok, origCurPrevTok)
                if ps == "read_error" or cs == "read_error" then
                    allClean = false
                elseif (ps == "match" or ps == "present_invalid") and cs == "match" then
                    _rmChecked(prev)
                end
            end
            if prevOldDs == "read_error" then
                allClean = false
            elseif prevOldDs ~= "missing" then
                _rmChecked(prevOld)
            end
        elseif prevOldDs == "read_error" or prevOldDs == "present_invalid" then
            allClean = false
        elseif prevOldDs == "valid" then
            local prevDs = _dirState(prev)
            local prevShiftState = (prevDs == "present_invalid") and "present_invalid"
                or ((origCurTok ~= nil and prevDs == "valid") and _dirMatchesTok(prev, origCurTok, origCurPrevTok)
                or (prevDs == "missing" and "missing" or (prevDs == "valid" and "mismatch" or "read_error")))
            local prevOldDiffers = false
            local prevOldCheckErr = false
            if origPrevTok ~= nil then
                prevOldDiffers = (origPrevTok ~= origCurTok)
            elseif origCurTok ~= nil then
                local poState = _dirMatchesTok(prevOld, origCurTok, origCurPrevTok)
                if poState == "read_error" then
                    prevOldCheckErr = true
                elseif poState == "mismatch" then
                    prevOldDiffers = true
                end
            end
            if prevShiftState == "read_error" or prevOldCheckErr then
                allClean = false
            elseif prevShiftState == "missing" then
                if not _moveDir(prevOld, prev) then allClean = false end
            elseif prevShiftState == "present_invalid" or (prevShiftState == "match" and prevOldDiffers) then
                if not _removeDir(prev) or _dirState(prev) ~= "missing" then
                    allClean = false
                elseif not _moveDir(prevOld, prev) then
                    allClean = false
                end
            end
            local postPrevDs = _dirState(prev)
            local postShift = (origCurTok ~= nil and prevOldDiffers and postPrevDs ~= "missing") and _dirMatchesTok(prev, origCurTok, origCurPrevTok) or "mismatch"
            if postPrevDs == "valid" and postShift == "mismatch" then
                _rmChecked(prevOld)
            else
                allClean = false
            end
        elseif txn.hadPrev == false and origCurTok ~= nil then
            local ps = _dirMatchesTok(prev, origCurTok, origCurPrevTok)
            local cs = _dirMatchesTok(cur, origCurTok, origCurPrevTok)
            if ps == "read_error" or cs == "read_error" then
                allClean = false
            elseif (ps == "match" or ps == "present_invalid") and cs == "match" then
                _rmChecked(prev)
            end
        elseif txn.hadPrev == true then
            if _dirState(prev) ~= "valid" then
                allClean = false
            end
        end

        -- Step 3: restore chapter-XX if modified or missing.
        local origChTok = (type(txn.origChToken) == "string" and txn.origChToken ~= "") and txn.origChToken or nil
        local chOldDs = (chDst and chOld) and _dirState(chOld) or "missing"
        local chWasValid
        if txn.chWasValid ~= nil then
            chWasValid = (txn.chWasValid == true)
        else
            chWasValid = (origChTok ~= nil or chOldDs == "valid")
        end
        if chDst and txn.hadCh == true and not chWasValid then
            local chDs = _dirState(chDst)
            if chDs == "read_error" then
                allClean = false
            elseif chDs == "present_invalid" then
                _rmChecked(chDst)
            elseif chDs == "valid" and pendTok ~= nil then
                local chs = _dirMatchesTok(chDst, pendTok, prevAllowedTok)
                if chs == "read_error" then
                    allClean = false
                elseif chs == "match" or chs == "present_invalid" then
                    _rmChecked(chDst)
                end
            end
            if chOldDs == "read_error" then
                allClean = false
            elseif chOldDs ~= "missing" then
                _rmChecked(chOld)
            end
        elseif chOldDs == "read_error" or chOldDs == "present_invalid" then
            allClean = false
        elseif chDst and chOldDs == "valid" then
            local chDs = _dirState(chDst)
            local chState = (chDs == "present_invalid") and "present_invalid"
                or ((pendTok ~= nil and chDs == "valid") and _dirMatchesTok(chDst, pendTok, prevAllowedTok)
                or (chDs == "missing" and "missing" or (chDs == "valid" and "mismatch" or "read_error")))
            if chState == "read_error" then
                allClean = false
            elseif chState == "missing" or chState == "match" or chState == "present_invalid" then
                if chState == "match" or chState == "present_invalid" then
                    if not _removeDir(chDst) or _dirState(chDst) ~= "missing" then allClean = false end
                end
                if _dirState(chDst) == "missing" then
                    if not _moveDir(chOld, chDst) then allClean = false end
                end
            end
            local postChDs = _dirState(chDst)
            local postCh = (pendTok ~= nil) and _dirMatchesTok(chDst, pendTok, prevAllowedTok)
                or (postChDs == "valid" and "mismatch" or (postChDs == "missing" and "missing" or "read_error"))
            if postChDs == "valid" and postCh == "mismatch" then
                _rmChecked(chOld)
            else
                allClean = false
            end
        elseif chDst and txn.hadCh == false and pendTok ~= nil then
            local chs = _dirMatchesTok(chDst, pendTok, prevAllowedTok)
            if chs == "match" or chs == "present_invalid" then
                _rmChecked(chDst)
            elseif chs == "read_error" then
                allClean = false
            end
        elseif chDst and txn.hadCh == true then
            local chDs = _dirState(chDst)
            if chDs ~= "valid" then
                allClean = false
            elseif pendTok ~= nil and _dirMatchesTok(chDst, pendTok, prevAllowedTok) ~= "mismatch" then
                allClean = false
            end
        end

        _rmChecked(curStaging)
        _rmChecked(prevStaging)
        _rmChecked(chStaging)
    end
    if allClean then
        if not _removeFile(txnPath) then
            return false
        end
    end
    return allClean
end

local function _reconcileBackupRotation(runId)
    local broot = CBRIRN.GetRunBackupRoot(runId)
    if not broot then return true end
    local txnPath = broot .. _sep(broot) .. ".rot_txn.json"
    if CBRIRN.ReadFile(txnPath) == nil and _checkPathMissing(txnPath) then return true end
    local okW, resW = CBRIRN.WithRunLock(runId, function()
        local freshJ, freshSt = CBRIRN.LoadJournal(runId)
        if freshSt == "read_error" then
            return false
        end
        return _reconcileBackupRotationLocked(runId, (freshSt == "ok") and freshJ or nil)
    end)
    return okW == true and resW ~= false
end

local function _leaseReloadBatchId(runId, snapTbl)
    local snapKeys = {}
    if type(snapTbl) == "table" then
        for ck, cv in pairs(snapTbl) do
            local seqVal = (type(cv) == "table") and tonumber(cv.seq) or tonumber(cv)
            snapKeys[#snapKeys + 1] = tostring(ck) .. "@" .. tostring(seqVal or 0)
        end
    end
    table.sort(snapKeys)
    return "lease:" .. tostring(runId) .. ":" .. table.concat(snapKeys, ",")
end

function CBRIRN.FlushExpiredCombatLeases(profile)
    if type(profile) ~= "table" or not profile.runId or profile.runId == "" then return false end
    if (tonumber(profile.ironman) or 0) ~= 1 then return true end
    local st = CBRIRN._state
    if st.journalQuarantined and st.quarantineRunId == profile.runId then return false end
    -- Account initial load rollback + expired combat lease in one atomic SyncOnLoad decision.
    if st.loadPenaltyEvaluatedForProfile ~= profile then
        return CBRIRN.SyncOnLoad(profile) ~= nil
    end
    local freshJ, freshSt = CBRIRN.LoadJournal(profile.runId)
    if freshSt ~= "ok" or type(freshJ) ~= "table" then return false end
    local nowEpoch = _nowEpoch()
    local fCS = _normalizeCombatSessions(freshJ)
    local fHB = (type(freshJ.combatHeartbeats) == "table") and freshJ.combatHeartbeats or {}
    local clearSnap = {}
    local myTag = CBRIRN._sessionSalt
    for ck, cv in pairs(fCS) do
        if (cv % 2) == 1 and ck ~= myTag then
            local hb = tonumber(fHB[ck]) or 0
            if ck == "_legacy" or hb == 0 or (nowEpoch - hb) >= CBRIRN.COMBAT_LEASE_SECONDS then
                clearSnap[ck] = { seq = cv, hb = hb }
            end
        end
    end
    if next(clearSnap) == nil then return true end
    local jClone = _cloneJournal(freshJ)
    jClone.dirtyCombat = (st.inCombat and true or false) and 1 or 0
    if CBRIRN.SaveJournal(jClone, false, false, nil, false, {
        clearCombatSnapshot = clearSnap,
        applyLeaseReloadInLock = true,
        reassertOwnerTag = (st.inCombat and true or false) and myTag or nil,
    }) then
        if type(st.foreignCombatWatch) == "table" and type(st.journal) == "table" then
            local afterCS = _normalizeCombatSessions(st.journal)
            for ck, _ in pairs(clearSnap) do
                if (tonumber(afterCS[ck]) or 0) % 2 ~= 1 then
                    st.foreignCombatWatch[ck] = nil
                end
            end
        end
        _syncProfileFromCommittedJournal(profile, st.journal)
        return true
    end
    return false
end

function CBRIRN.SyncOnLoad(profile)
    local isIronman = (tonumber(profile and profile.ironman) or 0) == 1
    if isIronman then
        if profile._initialLoadSeq == nil then
            profile._initialLoadSeq = tonumber(profile.activeSnapshotSeq) or 0
        end
        if profile._loadedWorldSeq == nil then
            profile._loadedWorldSeq = tonumber(profile._initialLoadSeq) or (tonumber(profile.activeSnapshotSeq) or 0)
        end
        if profile._loadedWorldToken == nil and type(profile.committedCheckpointToken) == "string" and profile.committedCheckpointToken ~= "" then
            profile._loadedWorldToken = profile.committedCheckpointToken
        end
    end
    local j = _ensureJournal(profile, true)
    if not j then return nil end
    local st = CBRIRN._state
    if isIronman and CBRIRN.IsStorageAvailable() then
        pcall(_reconcileBackupRotation, profile.runId)
    end
    if st.loadedCheckedForRun == profile.runId and not _hasPendingDeltas(profile.runId, profile) then
        _refreshForeignCombatWatch(j)
        return j
    end

    local jClone = _cloneJournal(j)
    local dirty = false
    local isFirstLoadForProfile = (st.loadPenaltyEvaluatedForProfile ~= profile)
    if isFirstLoadForProfile then
        st.loadPenaltyEvaluatedForProfile = profile
        local saveSeq = tonumber(profile._loadedWorldSeq) or tonumber(profile._initialLoadSeq) or (tonumber(profile.activeSnapshotSeq) or 0)
        local saveTok = (type(profile._loadedWorldToken) == "string" and profile._loadedWorldToken ~= "")
            and profile._loadedWorldToken or nil
        local jSeq = tonumber(jClone.activeSnapshotSeq) or 0
        local jTok = (type(jClone.committedToken) == "string" and jClone.committedToken ~= "")
            and jClone.committedToken or nil
        profile._pendingAuthProfile = true
        profile._evaluatedJournalSeq = jSeq
        profile._evaluatedJournalTok = jTok
        -- Promote stagedSnapshotSeq ONLY when it matches the committed journal seq AND exact checkpoint token.
        local stagedSeq = tonumber(profile.stagedSnapshotSeq) or 0
        local stagedTok = (type(profile.stagedCheckpointToken) == "string" and profile.stagedCheckpointToken ~= "")
            and profile.stagedCheckpointToken or nil
        if stagedSeq > 0 and stagedSeq == jSeq and stagedSeq > saveSeq then
            if (jTok == nil and stagedTok == nil) or (jTok ~= nil and stagedTok == jTok) then
                saveSeq = stagedSeq
                saveTok = jTok
                profile._loadedWorldSeq = saveSeq
                profile._loadedWorldToken = saveTok
                profile.committedCheckpointToken = saveTok
            end
        end
        profile.stagedSnapshotSeq = nil
        profile.stagedCheckpointToken = nil

        -- Distinguish abandoned combat markers from live peer sessions via combatHeartbeats (R24).
        local nowEp = _nowEpoch()
        local jCS = _normalizeCombatSessions(jClone)
        local jHB = (type(jClone.combatHeartbeats) == "table") and jClone.combatHeartbeats or {}
        local csSnap = {}
        local hasAbandonedCombat = false
        st.foreignCombatWatch = {}
        for ck, cv in pairs(jCS) do
            if (cv % 2) == 1 then
                local hb = tonumber(jHB[ck]) or 0
                local abandoned = (ck == "_legacy")
                    or (ck == CBRIRN._sessionSalt)
                    or (hb == 0)
                    or ((nowEp - hb) >= CBRIRN.COMBAT_LEASE_SECONDS)
                if abandoned then
                    csSnap[ck] = { seq = cv, hb = hb }
                    hasAbandonedCombat = true
                else
                    st.foreignCombatWatch[ck] = { seq = cv, hb = hb }
                end
            end
        end
        st.lastLeaseCheckEpoch = nowEp

        if isIronman and saveSeq > jSeq then
            -- Never advance journal activeSnapshotSeq without a valid committed token (R06).
            jClone.journalContinuityLost = 1
            profile.journalContinuityLost = true
            dirty = true
        end
        local sameSeqMismatch = isIronman and jSeq > 0 and jTok ~= nil and saveSeq == jSeq and saveTok ~= nil and saveTok ~= jTok
        local manualFallbackSameSeq = isIronman and jSeq > 0 and jTok ~= nil and saveSeq == jSeq and saveTok == nil
            and (profile._importedFromSave == true or (tonumber(profile.manualSaveFallbackUsed) or 0) ~= 0)
        if manualFallbackSameSeq then
            jClone.manualSaveFallbackUsed = 1
            profile.manualSaveFallbackUsed = 1
            dirty = true
        end
        local rolledBack = isIronman and ((saveSeq < jSeq) or sameSeqMismatch)
        if isIronman and rolledBack then
            local reloadBatchId = _allocLiveBatchId(profile.runId, profile)
            local pb = _ensureProfileBatch(profile, reloadBatchId)
            pb.emergencyReloads = (tonumber(pb.emergencyReloads) or 0) + 1
            local qb = _ensureQuarantineBatch(profile.runId, reloadBatchId)
            qb.emergencyReloads = math.max(tonumber(qb.emergencyReloads) or 0, pb.emergencyReloads)
            _syncLegacyUncommittedView(profile)
            profile._leaseReloadPending = nil
        elseif isIronman and hasAbandonedCombat then
            -- Charge abandoned combat lease reload strictly inside the journal lock merge
            -- so a peer session renewing its heartbeat before SaveJournal is never charged.
            profile._leaseReloadPending = true
        else
            profile._leaseReloadPending = nil
        end
        profile._pendingLoadReload = nil
        profile._needClearDirtyCombat = hasAbandonedCombat and true or false
        if hasAbandonedCombat then
            profile._clearCombatSnapshot = csSnap
        else
            profile._clearCombatSnapshot = nil
        end
    end

    _syncProfileFromCommittedJournal(profile, jClone)

    if (tonumber(profile.deaths) or 0) ~= (tonumber(jClone.deaths) or 0) then
        jClone.deaths = profile.deaths; dirty = true
    end
    if (tonumber(profile.consoleInterventions) or 0) ~= (tonumber(jClone.consoleInterventions) or 0) then
        jClone.consoleInterventions = profile.consoleInterventions; dirty = true
    end
    if (tonumber(profile.emergencyReloads) or 0) ~= (tonumber(jClone.emergencyReloads) or 0) then
        jClone.emergencyReloads = profile.emergencyReloads; dirty = true
    end
    if profile.journalContinuityLost == true and (tonumber(jClone.journalContinuityLost) or 0) ~= 1 then
        jClone.journalContinuityLost = 1; dirty = true
    end
    if (tonumber(profile.manualSaveFallbackUsed) or 0) ~= 0 and (tonumber(jClone.manualSaveFallbackUsed) or 0) ~= 1 then
        jClone.manualSaveFallbackUsed = 1; dirty = true
    end
    if profile._needClearDirtyCombat then
        local targetDirty = st.inCombat and 1 or 0
        -- Only mark dirty for save; _mergeJournalStates clears solely abandoned sessions in clearCombatSnapshot.
        if (tonumber(jClone.dirtyCombat) or 0) ~= targetDirty or next(profile._clearCombatSnapshot or {}) ~= nil then
            jClone.dirtyCombat = targetDirty
            dirty = true
        end
    end

    -- Merge emitted campaigns monotonically between save marshal and journal.
    jClone.emittedCampaigns = _newJsonObj(jClone.emittedCampaigns)
    profile.emittedCampaigns = type(profile.emittedCampaigns) == "table" and profile.emittedCampaigns or {}
    for k, v in pairs(profile.emittedCampaigns) do
        if type(k) == "string" and k ~= "" and k:find("%c") == nil and v == true and not jClone.emittedCampaigns[k] then
            jClone.emittedCampaigns[k] = true
            dirty = true
        end
    end
    for k, v in pairs(jClone.emittedCampaigns) do
        if v == true then profile.emittedCampaigns[k] = true end
    end

    if isIronman then
        if dirty then
            _recordFlushedBatches(jClone, profile.runId, profile)
            local clearSnap = (profile._needClearDirtyCombat == true) and profile._clearCombatSnapshot or nil
            if st.inCombat then
                st.ownCombatDirty = true
            end
            if CBRIRN.SaveJournal(jClone, false, false, nil, false, {
                clearCombatSnapshot = clearSnap,
                applyLeaseReloadInLock = (clearSnap ~= nil and profile._leaseReloadPending == true),
                reassertOwnerTag = (clearSnap ~= nil and st.inCombat) and CBRIRN._sessionSalt or nil,
            }) then
                CBRIRN._quarantineDeltas[profile.runId] = nil
                profile._irnBatches = nil
                profile._irnUncommitted = nil
                profile._pendingLoadReload = nil
                profile._needClearDirtyCombat = nil
                profile._clearCombatSnapshot = nil
                profile._leaseReloadPending = nil
                profile._initialLoadSeq = nil
                st.loadedCheckedForRun = profile.runId
                -- Authorize the exact journal state evaluated at load time (never a newer concurrent commit,
                -- and never unfence an already-fenced stale session during counter-write retries).
                if profile._pendingAuthProfile == true and not st.staleSessionFenced then
                    st.authorizedJournalSeq = profile._evaluatedJournalSeq
                    st.authorizedJournalToken = profile._evaluatedJournalTok
                    st.staleSessionFenced = false
                    st.fencedAtJournalSeq = nil
                    profile._pendingAuthProfile = nil
                end
                _syncProfileFromCommittedJournal(profile, st.journal)
                _refreshForeignCombatWatch(st.journal)
                return st.journal
            end
            return nil
        else
            if st.storageWritable == nil then
                st._inSyncOnLoad = true
                local okW = CBRIRN.VerifyStorageWritable(profile)
                st._inSyncOnLoad = nil
                if not okW then return nil end
            end
            CBRIRN._quarantineDeltas[profile.runId] = nil
            profile._irnBatches = nil
            profile._irnUncommitted = nil
            profile._pendingLoadReload = nil
            profile._needClearDirtyCombat = nil
            profile._clearCombatSnapshot = nil
            profile._initialLoadSeq = nil
            local curJ = st.journal or j
            st.persistedDirtyCombat = (tonumber(curJ.dirtyCombat) or 0) ~= 0 and 1 or 0
            st.loadedCheckedForRun = profile.runId
            if profile._pendingAuthProfile == true and not st.staleSessionFenced then
                st.authorizedJournalSeq = profile._evaluatedJournalSeq
                st.authorizedJournalToken = profile._evaluatedJournalTok
                st.staleSessionFenced = false
                st.fencedAtJournalSeq = nil
                profile._pendingAuthProfile = nil
            end
            _syncProfileFromCommittedJournal(profile, curJ)
            _refreshForeignCombatWatch(curJ)
            return curJ
        end
    end
    st.loadedCheckedForRun = profile.runId
    return j
end

function CBRIRN.MarkCampaignEmitted(profile, campaign)
    local j = _ensureJournal(profile, true)
    if not j then return false end
    local camp = tostring(campaign or ""):upper()
    if camp == "" then return false end
    local jClone = _cloneJournal(j)
    jClone.emittedCampaigns = type(jClone.emittedCampaigns) == "table" and jClone.emittedCampaigns or {}
    profile.emittedCampaigns = type(profile.emittedCampaigns) == "table" and profile.emittedCampaigns or {}
    profile.emittedCampaigns[camp] = true
    if jClone.emittedCampaigns[camp] then return true end
    jClone.emittedCampaigns[camp] = true
    return CBRIRN.SaveJournal(jClone)
end

function CBRIRN.UpdateCounters(profile, delta)
    if type(profile) ~= "table" or type(delta) ~= "table" then return end
    local dDeaths = tonumber(delta.deaths) or 0
    local dReloads = tonumber(delta.emergencyReloads) or 0
    local dConsole = tonumber(delta.consoleInterventions) or 0
    if dDeaths == 0 and dReloads == 0 and dConsole == 0 then return end
    if (tonumber(profile.ironman) or 0) ~= 1 then
        if dDeaths ~= 0 then profile.deaths = (tonumber(profile.deaths) or 0) + dDeaths end
        if dReloads ~= 0 then profile.emergencyReloads = (tonumber(profile.emergencyReloads) or 0) + dReloads end
        if dConsole ~= 0 then profile.consoleInterventions = (tonumber(profile.consoleInterventions) or 0) + dConsole end
        return
    end
    CBRIRN._quarantineDeltas = CBRIRN._quarantineDeltas or {}
    local base = _ensureCommittedBase(profile)
    local batchId = _allocLiveBatchId(profile.runId, profile)
    local pb = _ensureProfileBatch(profile, batchId)
    local qb = _ensureQuarantineBatch(profile.runId, batchId)
    if dDeaths ~= 0 then
        pb.deaths = (tonumber(pb.deaths) or 0) + dDeaths
        qb.deaths = math.max(tonumber(qb.deaths) or 0, pb.deaths)
    end
    if dReloads ~= 0 then
        pb.emergencyReloads = (tonumber(pb.emergencyReloads) or 0) + dReloads
        qb.emergencyReloads = math.max(tonumber(qb.emergencyReloads) or 0, pb.emergencyReloads)
    end
    if dConsole ~= 0 then
        pb.consoleInterventions = (tonumber(pb.consoleInterventions) or 0) + dConsole
        qb.consoleInterventions = math.max(tonumber(qb.consoleInterventions) or 0, pb.consoleInterventions)
    end
    _syncLegacyUncommittedView(profile)
    local st = CBRIRN._state
    local lr = tonumber(profile._pendingLoadReload) or 0
    if (st.journalQuarantined and st.quarantineRunId == profile.runId) or _isJournalWriteBackedOff() then
        local memJ = (type(st.journal) == "table" and st.journal.runId == profile.runId) and st.journal or nil
        local effD, effR, effC = _effectiveDeltas(profile.runId, profile, memJ)
        if memJ then
            base.deaths = math.max(base.deaths, tonumber(memJ.deaths) or 0)
            base.emergencyReloads = math.max(base.emergencyReloads, tonumber(memJ.emergencyReloads) or 0)
            base.consoleInterventions = math.max(base.consoleInterventions, tonumber(memJ.consoleInterventions) or 0)
        end
        profile.deaths = math.min(_MAX_JOURNAL_INT, base.deaths + effD)
        profile.emergencyReloads = math.min(_MAX_JOURNAL_INT, base.emergencyReloads + effR + lr)
        profile.consoleInterventions = math.min(_MAX_JOURNAL_INT, base.consoleInterventions + effC)
        return
    end
    local j = _ensureJournal(profile, true)
    local effD, effR, effC = _effectiveDeltas(profile.runId, profile, j)
    if not j then
        profile.deaths = math.min(_MAX_JOURNAL_INT, base.deaths + effD)
        profile.emergencyReloads = math.min(_MAX_JOURNAL_INT, base.emergencyReloads + effR + lr)
        profile.consoleInterventions = math.min(_MAX_JOURNAL_INT, base.consoleInterventions + effC)
        return
    end
    local jClone = _cloneJournal(j)
    base.deaths = math.max(base.deaths, tonumber(j.deaths) or 0)
    base.emergencyReloads = math.max(base.emergencyReloads, tonumber(j.emergencyReloads) or 0)
    base.consoleInterventions = math.max(base.consoleInterventions, tonumber(j.consoleInterventions) or 0)
    jClone.deaths = math.min(_MAX_JOURNAL_INT, base.deaths + effD)
    jClone.emergencyReloads = math.min(_MAX_JOURNAL_INT, base.emergencyReloads + effR + lr)
    jClone.consoleInterventions = math.min(_MAX_JOURNAL_INT, base.consoleInterventions + effC)
    profile.deaths = jClone.deaths
    profile.emergencyReloads = jClone.emergencyReloads
    profile.consoleInterventions = jClone.consoleInterventions
    _recordFlushedBatches(jClone, profile.runId, profile)
    if CBRIRN.SaveJournal(jClone) then
        CBRIRN._quarantineDeltas[profile.runId] = nil
        profile._irnBatches = nil
        profile._irnUncommitted = nil
        if lr > 0 then
            profile._pendingLoadReload = nil
        end
        _syncProfileFromCommittedJournal(profile, CBRIRN._state.journal)
    end
end

_setRetryBackoff = function()
    local st = CBRIRN._state
    local now = _nowEpoch()
    st.retryBackoffEpoch = now
    st.retryBackoffUntil = now + 30
    local curTick = (type(_G.CBRCHM) == "table" and type(_G.CBRCHM._getWorldTick) == "function")
        and _G.CBRCHM._getWorldTick() or nil
    st.retryBackoffTick = (type(curTick) == "number") and (curTick + 450) or nil
end

_isInRetryBackoff = function()
    local st = CBRIRN._state
    local untilEp = tonumber(st.retryBackoffUntil) or 0
    if untilEp <= 0 then return false end
    local now = _nowEpoch()
    if now < untilEp then
        if st.retryBackoffEpoch ~= nil and now == st.retryBackoffEpoch and st.retryBackoffTick ~= nil then
            local curTick = (type(_G.CBRCHM) == "table" and type(_G.CBRCHM._getWorldTick) == "function")
                and _G.CBRCHM._getWorldTick() or nil
            if type(curTick) == "number" and curTick >= st.retryBackoffTick then
                return false
            end
        end
        return true
    end
    return false
end

local function _mentionsExpectedToken(gamData, slotTok, expectedToken)
    if type(expectedToken) ~= "string" or expectedToken == "" then
        return false
    end
    if slotTok == expectedToken then return true end
    return type(gamData) == "string" and gamData:find(expectedToken, 1, true) ~= nil
end

_hasCleanExpectedToken = function(gamData, slotTok, expectedToken, prevAllowedToken)
    if type(expectedToken) ~= "string" or expectedToken == "" then
        return false
    end
    local hasPrev = (type(prevAllowedToken) == "string" and prevAllowedToken ~= "")
    local sawExpected = false
    local sawOtherTok = false
    if type(gamData) == "string" and gamData ~= "" then
        for tokBody in gamData:gmatch("<CEBGTOK:([^>]+)>") do
            local fullTok = "<CEBGTOK:" .. tokBody .. ">"
            if fullTok == expectedToken then
                sawExpected = true
            elseif hasPrev and fullTok == prevAllowedToken then
                -- Legitimate predecessor committedCheckpointToken serialized alongside stagedCheckpointToken.
            else
                sawOtherTok = true
            end
        end
    end
    if sawOtherTok then return false end
    if sawExpected then return true end
    return slotTok == expectedToken
end

local function _readSaveFileBytes(dirPath, upName, loName)
    local s = _sep(dirPath)
    local pUp = dirPath .. s .. upName
    local pLo = dirPath .. s .. loName
    if type(CBRIRN._readOverride) == "function" then
        local d = CBRIRN._readOverride(pUp)
        if type(d) == "string" then return d, true end
        if not _checkPathMissing(pUp) then return nil, false end
        d = CBRIRN._readOverride(pLo)
        if type(d) == "string" then return d, true end
        return nil, _checkPathMissing(pLo)
    end
    local ioPatched = (type(io) == "table" and CBRIRN._origIoOpen ~= nil and io.open ~= CBRIRN._origIoOpen)
    if not ioPatched and _isWindowsPath(dirPath) then
        local w = _getWin32()
        if w then
            local data, err = w.readFile(pUp)
            if type(data) == "string" then return data, true end
            if err ~= 2 and err ~= 3 then return nil, false end
            data, err = w.readFile(pLo)
            if type(data) == "string" then return data, true end
            return nil, (err == 2 or err == 3)
        end
    end
    if type(io) ~= "table" or type(io.open) ~= "function" then return nil, true end
    local f = io.open(pUp, "rb")
    if not f then
        if not _checkPathMissing(pUp) then return nil, false end
        f = io.open(pLo, "rb")
        if not f then
            return nil, _checkPathMissing(pLo)
        end
    end
    local data = _readExactOpenFile(f)
    if data == nil then return nil, false end
    return data, true
end

_readGamBytes = function(dirPath)
    return _readSaveFileBytes(dirPath, "BALDUR.GAM", "BALDUR.gam")
end

_readSavBytes = function(dirPath)
    return _readSaveFileBytes(dirPath, "BALDUR.SAV", "BALDUR.sav")
end

local function _gamBelongsToAnotherRun(dirPath, runId, expectedToken, expectedSeq, gamDataOpt, prevAllowedToken)
    local data = (type(gamDataOpt) == "string") and gamDataOpt or _readGamBytes(dirPath)
    if not data or data == "" then return false end
    local hasPrev = (type(prevAllowedToken) == "string" and prevAllowedToken ~= "")
    local sawExpected = false
    local sawPrev = false
    local sawOtherTok = false
    for tokBody in data:gmatch("<CEBGTOK:([^>]+)>") do
        local fullTok = "<CEBGTOK:" .. tokBody .. ">"
        if expectedToken and expectedToken ~= "" and fullTok == expectedToken then
            sawExpected = true
        elseif hasPrev and fullTok == prevAllowedToken then
            sawPrev = true
        else
            sawOtherTok = true
        end
    end
    if sawOtherTok then
        -- Any delimited checkpoint token that does not match expectedToken (or its exact predecessor) belongs to another run or an aborted/older checkpoint.
        return true
    end
    if sawExpected then
        return false
    end
    if sawPrev and expectedToken and expectedToken ~= "" then
        return true
    end
    if data:find("CEBG_RunProfile", 1, true) then
        local foundRun = data:match("run%-[A-Za-z0-9_%-]+")
        if foundRun and foundRun ~= runId then
            return true
        end
        if expectedSeq and expectedSeq > 0 then
            local tokRun, tokSeq = data:match("(run%-[A-Za-z0-9_%-]+)#(%d+)#%d+")
            if tokRun == runId and tonumber(tokSeq) and tonumber(tokSeq) < expectedSeq then
                return true
            end
        end
    end
    return false
end

local function _readBackupPairViaOverride(dirPath)
    local s = _sep(dirPath)
    local gData = CBRIRN._readOverride(dirPath .. s .. "BALDUR.GAM")
    if type(gData) ~= "string" then gData = CBRIRN._readOverride(dirPath .. s .. "BALDUR.gam") end
    local sData = CBRIRN._readOverride(dirPath .. s .. "BALDUR.SAV")
    if type(sData) ~= "string" then sData = CBRIRN._readOverride(dirPath .. s .. "BALDUR.sav") end
    return gData, sData
end

local function _verifyCopiedBackupDir(dirPath, runId, pending)
    if _hasIncompleteRestoreMarker(dirPath) then return false end
    local prevTok = pending and pending.prevCommittedToken or nil
    if type(CBRIRN._saveSignatureOverride) == "function" then
        return not _gamBelongsToAnotherRun(dirPath, runId, pending and pending.token, pending and pending.pendingSeq, nil, prevTok)
    end
    if type(CBRIRN._readOverride) == "function" then
        local gData, sData = _readBackupPairViaOverride(dirPath)
        if type(gData) ~= "string" or type(sData) ~= "string" then return false end
        if not CBRIRN._validateGamBytes(gData) or not CBRIRN._validateSavBytes(sData) then return false end
        if _gamBelongsToAnotherRun(dirPath, runId, pending and pending.token, pending and pending.pendingSeq, gData, prevTok) then
            return false
        end
        if pending and pending.token and pending.token ~= "" and pending.requireExactTok ~= false and not _hasCleanExpectedToken(gData, nil, pending.token, prevTok) then
            return false
        end
        if pending and pending.expectedGamBytes ~= nil and gData ~= pending.expectedGamBytes then
            return false
        end
        if pending and pending.expectedSavBytes ~= nil and sData ~= pending.expectedSavBytes then
            return false
        end
        return true
    end
    local parts = _saveFileSignatureParts(dirPath)
    if not parts then return false end
    if _gamBelongsToAnotherRun(dirPath, runId, pending and pending.token, pending and pending.pendingSeq, parts.gamBytes, prevTok) then
        return false
    end
    if pending and pending.token and pending.token ~= "" and pending.requireExactTok ~= false and not _hasCleanExpectedToken(parts.gamBytes, nil, pending.token, prevTok) then
        return false
    end
    if pending and pending.expectedGamHash and parts.gam ~= pending.expectedGamHash then
        return false
    end
    if pending and pending.expectedSavHash and parts.sav ~= pending.expectedSavHash then
        return false
    end
    if type(pending) == "table" and pending.expectedGamHash == nil and parts.gam ~= nil and parts.sav ~= nil then
        pending.expectedGamHash = parts.gam
        pending.expectedSavHash = parts.sav
    end
    return true
end

local function _stageAndVerifyBackup(runId, srcDir, stagingDir, pending)
    _removeDir(stagingDir)
    if not CBRIRN._ensureDir(stagingDir) then return false end
    if not CBRIRN._copyDir(srcDir, stagingDir) then
        _removeDir(stagingDir)
        return false
    end
    if not _verifyCopiedBackupDir(stagingDir, runId, pending) then
        _removeDir(stagingDir)
        return false
    end
    if not _writeRunMarker(stagingDir, runId) then
        _removeDir(stagingDir)
        return false
    end
    return true
end

local function _swapDirIntoPlace(stagingDir, dstDir, oldDir)
    local hadOld = CBRIRN._dirExists(dstDir)
    if hadOld then
        _removeDir(oldDir)
        if not _moveDir(dstDir, oldDir) then
            return false, false
        end
    end
    if not _moveDir(stagingDir, dstDir) then
        if hadOld then _moveDir(oldDir, dstDir) end
        return false, false
    end
    return true, hadOld
end

local function _commitPendingBackup(profile, pending, savedDir)
    if not profile or not pending or not savedDir or not profile.runId or profile.runId == "" then
        if profile then
            profile.stagedSnapshotSeq = nil
            profile.stagedCheckpointToken = nil
        end
        _setRetryBackoff()
        return false
    end
    local rootLock = CBRIRN.GetProfileRoot()
    if not rootLock or not CBRIRN._ensureDir(rootLock .. _sep(rootLock) .. "Ironman") then
        profile.stagedSnapshotSeq = nil
        profile.stagedCheckpointToken = nil
        _setRetryBackoff()
        return false
    end
    local lockOk, lockErr = _acquireRunLock(profile.runId)
    if not lockOk then
        if lockErr ~= "lock_busy" then
            CBRIRN._state.storageWritable = false
            _markJournalWriteFailed()
        end
        profile.stagedSnapshotSeq = nil
        profile.stagedCheckpointToken = nil
        _setRetryBackoff()
        return false
    end
    local function _commitLocked()
    local j = _ensureJournal(profile, true)
    if not j or not pending or not savedDir then
        if profile then
            profile.stagedSnapshotSeq = nil
            profile.stagedCheckpointToken = nil
        end
        _setRetryBackoff()
        return false
    end
    local okRec, recClean = pcall(_reconcileBackupRotationLocked, profile.runId, j)
    if not okRec or recClean == false then
        profile.stagedSnapshotSeq = nil
        profile.stagedCheckpointToken = nil
        _setRetryBackoff()
        return false
    end
    if pending.runId ~= profile.runId then
        profile.stagedSnapshotSeq = nil
        profile.stagedCheckpointToken = nil
        _setRetryBackoff()
        return false
    end
    -- Reject superseded checkpoints BEFORE staging or touching interval-cur / interval-prev / chapter-XX.
    local curSeq = tonumber(j.activeSnapshotSeq) or 0
    if (tonumber(pending.pendingSeq) or 0) <= curSeq then
        _syncProfileFromCommittedJournal(profile, j)
        profile.stagedSnapshotSeq = nil
        profile.stagedCheckpointToken = nil
        return false
    end
    if not CBRIRN._dirExists(savedDir)
        or (type(CBRIRN._requestSaveOverride) ~= "function" and type(CBRIRN._saveSignatureOverride) ~= "function" and _saveFileSignatureParts(savedDir) == nil)
        or _gamBelongsToAnotherRun(savedDir, profile.runId, pending.token, pending.pendingSeq, nil, pending.prevCommittedToken) then
        profile.stagedSnapshotSeq = nil
        profile.stagedCheckpointToken = nil
        _setRetryBackoff()
        return false
    end

    local existingMarker = _readRunMarker(savedDir)
    if existingMarker and existingMarker ~= "" and existingMarker ~= profile.runId then
        local overwrote = pending.overwroteSlot == true
        if not overwrote then
            profile.stagedSnapshotSeq = nil
            profile.stagedCheckpointToken = nil
            _setRetryBackoff()
            return false
        end
    end

    local backupRoot = CBRIRN.GetRunBackupRoot(profile.runId)
    if not backupRoot or not CBRIRN._ensureDir(backupRoot) then
        profile.stagedSnapshotSeq = nil
        profile.stagedCheckpointToken = nil
        _setRetryBackoff()
        return false
    end
    local s = _sep(backupRoot)
    local chapter = tonumber(pending.chapter) or 0
    local committedCh = tonumber(j.lastChapter) or 0
    local chCandidate = (chapter > 0) and string.format("%s%schapter-%02d", backupRoot, s, chapter) or nil
    local needChapter = (chapter > 0) and (chapter > committedCh)
    if chapter > 0 and chapter == committedCh and chCandidate ~= nil then
        if type(CBRIRN._saveSignatureOverride) ~= "function" then
            local chCandSt = _dirState(chCandidate)
            if chCandSt == "read_error" then
                profile.stagedSnapshotSeq = nil
                profile.stagedCheckpointToken = nil
                _setRetryBackoff()
                return false
            end
            needChapter = (chCandSt ~= "valid")
        else
            needChapter = not CBRIRN._dirExists(chCandidate)
        end
    end
    local opTag = _sessionTag()
    local cur = backupRoot .. s .. "interval-cur"
    local prev = backupRoot .. s .. "interval-prev"
    local curStagingLeaf = "interval-cur." .. opTag .. ".staging"
    local prevOldLeaf = "interval-prev." .. opTag .. ".old"
    local curStaging = backupRoot .. s .. curStagingLeaf
    local prevOld = backupRoot .. s .. prevOldLeaf
    local chDstLeaf = needChapter and string.format("chapter-%02d", chapter) or nil
    local chStagingLeaf = chDstLeaf and (chDstLeaf .. "." .. opTag .. ".staging") or nil
    local chOldLeaf = chDstLeaf and (chDstLeaf .. "." .. opTag .. ".old") or nil
    local chDst = needChapter and chCandidate or nil
    local chStaging = chStagingLeaf and (backupRoot .. s .. chStagingLeaf) or nil
    local chOld = chOldLeaf and (backupRoot .. s .. chOldLeaf) or nil
    local useMockCopyOnly = (type(CBRIRN._copyDirOverride) == "function" and type(CBRIRN._moveDirOverride) ~= "function")

    local curPrevTok = (type(j.prevCommittedToken) == "string" and j.prevCommittedToken ~= "") and j.prevCommittedToken or nil
    local jOld = _cloneJournal(j)
    local jNew = _cloneJournal(j)
    jNew.activeSnapshotSeq = pending.pendingSeq
    jNew.committedToken = tostring(pending.token or "")
    jNew.prevCommittedToken = (type(pending.prevCommittedToken) == "string" and pending.prevCommittedToken ~= "") and pending.prevCommittedToken or ((type(j.committedToken) == "string" and j.committedToken ~= "") and j.committedToken or nil)
    if needChapter then
        jNew.lastChapter = chapter
    end

    -- Phase 1 (non-destructive): stage new backups & verify marker writes BEFORE touching cur/prev/chapter-XX.
    if not useMockCopyOnly then
        if not _stageAndVerifyBackup(profile.runId, savedDir, curStaging, pending) then
            profile.stagedSnapshotSeq = nil
            profile.stagedCheckpointToken = nil
            _setRetryBackoff()
            return false
        end
        if needChapter and not _stageAndVerifyBackup(profile.runId, savedDir, chStaging, pending) then
            _removeDir(curStaging)
            profile.stagedSnapshotSeq = nil
            profile.stagedCheckpointToken = nil
            _setRetryBackoff()
            return false
        end
    end
    if not _writeRunMarker(savedDir, profile.runId) then
        if not useMockCopyOnly then
            _removeDir(curStaging)
            if chStaging then _removeDir(chStaging) end
        end
        profile.stagedSnapshotSeq = nil
        profile.stagedCheckpointToken = nil
        _setRetryBackoff()
        return false
    end

    -- Phase 2: swap backups while retaining .old rollback copies, then commit <runId>.json.
    -- On ANY journal write failure, roll back directories so cur, prev, and chapter-XX remain intact.
    local promoted = true
    local curDirSt, prevDirSt, chDirSt = "missing", "missing", "missing"
    local cgFromState = nil
    if type(CBRIRN._saveSignatureOverride) ~= "function" then
        curDirSt, cgFromState = _dirState(cur)
        prevDirSt = _dirState(prev)
        chDirSt = needChapter and _dirState(chDst) or "missing"
        if curDirSt == "read_error" or prevDirSt == "read_error" or chDirSt == "read_error" then
            if not useMockCopyOnly then
                _removeDir(curStaging)
                if chStaging then _removeDir(chStaging) end
            end
            profile.stagedSnapshotSeq = nil
            profile.stagedCheckpointToken = nil
            _setRetryBackoff()
            return false
        end
        if needChapter and chapter == committedCh and chDirSt == "valid" then
            if not useMockCopyOnly and chStaging then _removeDir(chStaging) end
            needChapter = false
            chDst = nil
            chStaging = nil
            chOld = nil
            chDstLeaf = nil
            chStagingLeaf = nil
            chOldLeaf = nil
            jNew.lastChapter = j.lastChapter
        end
    else
        curDirSt = CBRIRN._dirExists(cur) and "valid" or "missing"
        prevDirSt = CBRIRN._dirExists(prev) and "valid" or "missing"
        chDirSt = (needChapter and CBRIRN._dirExists(chDst)) and "valid" or "missing"
    end
    local hadCur = (curDirSt ~= "missing")
    local hadPrev = (prevDirSt ~= "missing")
    local movedPrevOld = false
    local hadCh = needChapter and (chDirSt ~= "missing") or false
    local chMovedOld = false
    local curWasValid = (curDirSt == "valid")
    local prevWasValid = (prevDirSt == "valid")
    local chWasValid = needChapter and (chDirSt == "valid") or false
    local curIsCommitted = curWasValid
    local origCurTok = nil
    local origCurPrevTok = curPrevTok
    local origCurGam, origCurSav = nil, nil
    local origPrevTok, origPrevPrevTok = nil, nil
    local origChTok, origChPrevTok = nil, nil
    if hadPrev then
        origPrevTok, origPrevPrevTok = _readDirHighestToken(prev, profile.runId)
    end
    if hadCh and chDst then
        origChTok, origChPrevTok = _readDirHighestToken(chDst, profile.runId)
    end
    if hadCur and _hasIncompleteRestoreMarker(cur) then
        curIsCommitted = false
    elseif curIsCommitted and type(CBRIRN._saveSignatureOverride) ~= "function" then
        local cg, cgOk = _readGamBytes(cur)
        if not cgOk or (curDirSt == "valid" and type(cg) ~= "string") then
            if not useMockCopyOnly then
                _removeDir(curStaging)
                if chStaging then _removeDir(chStaging) end
            end
            profile.stagedSnapshotSeq = nil
            profile.stagedCheckpointToken = nil
            _setRetryBackoff()
            return false
        end
        if type(cg) ~= "string" and type(cgFromState) == "string" then cg = cgFromState end
        origCurGam = cg
        if type(CBRIRN._readOverride) == "function" then
            local cs, csOk = _readSavBytes(cur)
            if not csOk or (curDirSt == "valid" and type(cs) ~= "string") then
                if not useMockCopyOnly then
                    _removeDir(curStaging)
                    if chStaging then _removeDir(chStaging) end
                end
                profile.stagedSnapshotSeq = nil
                profile.stagedCheckpointToken = nil
                _setRetryBackoff()
                return false
            end
            origCurSav = cs
        end
        if type(j.committedToken) == "string" and j.committedToken ~= "" then
            curIsCommitted = curIsCommitted and (type(cg) == "string" and _hasCleanExpectedToken(cg, nil, j.committedToken, curPrevTok))
            if curIsCommitted then
                origCurTok = j.committedToken
            end
        elseif type(cg) == "string" then
            origCurTok, origCurPrevTok = _readDirHighestToken(cur, profile.runId)
            local escRun = tostring(profile.runId):gsub("(%W)", "%%%1")
            local curSeqNum = tonumber(j.activeSnapshotSeq) or 0
            local curTokSeq = nil
            local anyTok = cg:match("<CEBGTOK:[^>]+>")
            if anyTok then
                local tokRun, tokSeqStr = (origCurTok or anyTok):match("^<CEBGTOK:([^#<>]+)#(%d+)#%d+>$")
                if tokRun ~= profile.runId then
                    curIsCommitted = false
                else
                    curTokSeq = tonumber(tokSeqStr)
                    if curTokSeq ~= nil and curTokSeq > curSeqNum then
                        curIsCommitted = false
                    elseif origCurTok and not _hasCleanExpectedToken(cg, nil, origCurTok, origCurPrevTok) then
                        curIsCommitted = false
                    end
                end
            end
            if curIsCommitted and hadPrev then
                local pg = _readGamBytes(prev)
                if type(pg) == "string" then
                    local pSeq = tonumber(pg:match("<CEBGTOK:" .. escRun .. "#(%d+)#%d+>"))
                    if pSeq ~= nil and pSeq <= curSeqNum then
                        if curTokSeq == nil or (pSeq == curSeqNum and curTokSeq < pSeq) then
                            curIsCommitted = false
                        end
                    end
                end
            end
        end
    end
    local function _isJournalSuperseded()
        local dj, dst = CBRIRN.LoadJournal(profile.runId)
        return (dst == "ok" and type(dj) == "table" and (tonumber(dj.activeSnapshotSeq) or 0) > (tonumber(pending.prevSeq) or 0))
    end
    local function _copyBackupFilesFallback(srcDir, dstDir)
        if type(CBRIRN._copyDirOverride) == "function" then
            return CBRIRN._copyDirOverride(srcDir, dstDir) == true
        end
        local sp = _sep(srcDir)
        local dp = _sep(dstDir)
        local gamData, gamFn = nil, nil
        for _, fn in ipairs({ "BALDUR.GAM", "BALDUR.gam" }) do
            local d = CBRIRN.ReadFile(srcDir .. sp .. fn)
            if type(d) == "string" and CBRIRN._validateGamBytes(d) then
                gamData, gamFn = d, fn
                break
            end
        end
        local savData, savFn = nil, nil
        for _, fn in ipairs({ "BALDUR.SAV", "BALDUR.sav" }) do
            local d = CBRIRN.ReadFile(srcDir .. sp .. fn)
            if type(d) == "string" and CBRIRN._validateSavBytes(d) then
                savData, savFn = d, fn
                break
            end
        end
        if not gamData or not savData then
            return false
        end
        local markerPath = srcDir .. sp .. CBRIRN.RUN_MARKER_FILE
        local markerData = CBRIRN.ReadFile(markerPath)
        if markerData == nil and not _checkPathMissing(markerPath) then
            return false
        end
        if not CBRIRN._ensureDir(dstDir) then return false end
        local inprogPath = dstDir .. dp .. ".inprog_restore"
        if not CBRIRN.WriteFileAtomic(inprogPath, "1", true) then
            return false
        end
        if not CBRIRN.WriteFileAtomic(dstDir .. dp .. savFn, savData, true) then return false end
        if not CBRIRN.WriteFileAtomic(dstDir .. dp .. gamFn, gamData, true) then return false end
        if type(markerData) == "string" then
            if not CBRIRN.WriteFileAtomic(dstDir .. dp .. CBRIRN.RUN_MARKER_FILE, markerData, true) then
                return false
            end
        end
        if CBRIRN.ReadFile(dstDir .. dp .. gamFn) ~= gamData
            or CBRIRN.ReadFile(dstDir .. dp .. savFn) ~= savData then
            return false
        end
        _removeFile(inprogPath)
        if _hasIncompleteRestoreMarker(dstDir) then return false end
        return CBRIRN._dirExists(dstDir) == true
    end

    if useMockCopyOnly then
        -- Verify source before touching cur/prev/chapter-XX, snapshot pre-existing targets,
        -- verify copies before committing journal, and restore every target on failure.
        if not _verifyCopiedBackupDir(savedDir, profile.runId, pending) then
            profile.stagedSnapshotSeq = nil
            profile.stagedCheckpointToken = nil
            _setRetryBackoff()
            return false
        end
        local prevExpectedGam, prevExpectedSav = nil, nil
        if type(CBRIRN._saveSignatureOverride) ~= "function" and type(CBRIRN._readOverride) == "function" then
            local srcGam, srcSav = _readBackupPairViaOverride(savedDir)
            if type(srcGam) ~= "string" or type(srcSav) ~= "string" then
                profile.stagedSnapshotSeq = nil
                profile.stagedCheckpointToken = nil
                _setRetryBackoff()
                return false
            end
            if pending.expectedGamBytes == nil then pending.expectedGamBytes = srcGam end
            if pending.expectedSavBytes == nil then pending.expectedSavBytes = srcSav end
            if curIsCommitted then
                prevExpectedGam, prevExpectedSav = _readBackupPairViaOverride(cur)
            end
        end
        local prevBak = prev .. "." .. opTag .. ".bak"
        local curBak = cur .. "." .. opTag .. ".bak"
        local chBak = chDst and (chDst .. "." .. opTag .. ".bak") or nil
        if hadPrev and prevWasValid then _removeDir(prevBak); if not CBRIRN._copyDirOverride(prev, prevBak) then profile.stagedSnapshotSeq = nil; profile.stagedCheckpointToken = nil; _setRetryBackoff(); return false end end
        if hadCur and curWasValid then _removeDir(curBak); if not CBRIRN._copyDirOverride(cur, curBak) then if hadPrev and prevWasValid then _removeDir(prevBak) end; profile.stagedSnapshotSeq = nil; profile.stagedCheckpointToken = nil; _setRetryBackoff(); return false end end
        if hadCh and chWasValid then _removeDir(chBak); if not CBRIRN._copyDirOverride(chDst, chBak) then if hadPrev and prevWasValid then _removeDir(prevBak) end; if hadCur and curWasValid then _removeDir(curBak) end; profile.stagedSnapshotSeq = nil; profile.stagedCheckpointToken = nil; _setRetryBackoff(); return false end end
        local touchedCh, touchedPrev, touchedCur = false, false, false
        local prevExpect = nil
        if needChapter then
            if not _verifyRunLockHeld(profile.runId) then
                promoted = false
            else
                touchedCh = true
                _removeDir(chDst)
                if not CBRIRN._copyDirOverride(savedDir, chDst)
                    or not _verifyCopiedBackupDir(chDst, profile.runId, pending)
                    or not _writeRunMarker(chDst, profile.runId) then
                    promoted = false
                end
            end
        end
        if promoted then
            if curIsCommitted then
                if not _verifyRunLockHeld(profile.runId) then
                    promoted = false
                else
                    touchedPrev = true
                    _removeDir(prev)
                    local prevTok = origCurTok
                    if type(prevExpectedGam) == "string" and (prevTok == nil or prevExpectedGam:find(prevTok, 1, true) == nil) then
                        local escRun = tostring(profile.runId):gsub("(%W)", "%%%1")
                        local bestSq = -1
                        for sqS, nnS in prevExpectedGam:gmatch("<CEBGTOK:" .. escRun .. "#(%d+)#(%d+)>") do
                            local sq = tonumber(sqS) or 0
                            if sq > bestSq then
                                bestSq = sq
                                prevTok = "<CEBGTOK:" .. tostring(profile.runId) .. "#" .. sqS .. "#" .. nnS .. ">"
                            end
                        end
                    end
                    prevExpect = (prevTok ~= nil or prevExpectedGam ~= nil or prevExpectedSav ~= nil)
                        and { token = prevTok, prevCommittedToken = origCurPrevTok, expectedGamBytes = prevExpectedGam, expectedSavBytes = prevExpectedSav }
                        or nil
                    if not CBRIRN._copyDirOverride(curBak, prev)
                        or not CBRIRN._dirExists(prev)
                        or not _verifyCopiedBackupDir(prev, profile.runId, prevExpect)
                        or not _writeRunMarker(prev, profile.runId) then
                        promoted = false
                    end
                end
            end
            if promoted then
                if not _verifyRunLockHeld(profile.runId) then
                    promoted = false
                else
                    touchedCur = true
                    _removeDir(cur)
                    if not CBRIRN._copyDirOverride(savedDir, cur)
                        or not _verifyCopiedBackupDir(cur, profile.runId, pending)
                        or not _writeRunMarker(cur, profile.runId) then
                        promoted = false
                    end
                end
            end
        end
        local okSave, saveErr = false, nil
        if promoted then
            okSave, saveErr = CBRIRN.SaveJournal(jNew, false, false, pending.prevSeq)
        end
        if not promoted or not okSave then
            -- Re-check journal supersession and directory ownership BEFORE EACH target rollback
            -- so a competitor commit arriving between rollback steps is never overwritten.
            local function _isOurOrPartialMockDir(dirPath, expTok, expGam, expSav, expTbl)
                if not CBRIRN._dirExists(dirPath) then return true end
                if _verifyCopiedBackupDir(dirPath, profile.runId, expTbl) then return true end
                if type(CBRIRN._saveSignatureOverride) ~= "function" and type(CBRIRN._readOverride) == "function" then
                    local dg, ds = _readBackupPairViaOverride(dirPath)
                    if type(dg) == "string" and dg:find("<CEBGTOK:", 1, true) ~= nil then
                        if type(expTok) == "string" and expTok ~= "" and _hasCleanExpectedToken(dg, nil, expTok) then
                            return true
                        end
                        return false
                    end
                    if type(dg) ~= "string" or type(ds) ~= "string" then return true end
                    if expGam ~= nil and dg == expGam then return true end
                end
                if _readRunMarker(dirPath) == nil then return true end
                return false
            end
            local keepPrevBak, keepCurBak, keepChBak = (hadPrev and prevWasValid), (hadCur and curWasValid), (hadCh and chWasValid)
            if not touchedCh then
                keepChBak = false
            elseif _verifyRunLockHeld(profile.runId) then
                if _isOurOrPartialMockDir(chDst, pending.token, pending.expectedGamBytes, pending.expectedSavBytes, pending) then
                    if hadCh and chWasValid and chBak then
                        _removeDir(chDst)
                        if CBRIRN._copyDirOverride(chBak, chDst) and CBRIRN._dirExists(chDst) then
                            keepChBak = false
                        else
                            CBRIRN._state.storageWritable = false
                        end
                    else
                        if _removeDir(chDst) or not CBRIRN._dirExists(chDst) then
                            keepChBak = false
                        else
                            CBRIRN._state.storageWritable = false
                        end
                    end
                elseif CBRIRN._dirExists(chDst) then
                    keepChBak = false
                else
                    CBRIRN._state.storageWritable = false
                end
            else
                CBRIRN._state.storageWritable = false
            end
            if not touchedCur then
                keepCurBak = false
            elseif _verifyRunLockHeld(profile.runId) then
                if _isOurOrPartialMockDir(cur, pending.token, pending.expectedGamBytes, pending.expectedSavBytes, pending) then
                    if hadCur and curWasValid then
                        _removeDir(cur)
                        if CBRIRN._copyDirOverride(curBak, cur) and CBRIRN._dirExists(cur) then
                            keepCurBak = false
                        else
                            CBRIRN._state.storageWritable = false
                        end
                    else
                        if _removeDir(cur) or not CBRIRN._dirExists(cur) then
                            keepCurBak = false
                        else
                            CBRIRN._state.storageWritable = false
                        end
                    end
                elseif CBRIRN._dirExists(cur) then
                    keepCurBak = false
                else
                    CBRIRN._state.storageWritable = false
                end
            else
                CBRIRN._state.storageWritable = false
            end
            if not touchedPrev then
                keepPrevBak = false
            else
                local prevTokOnly = (type(prevExpect) == "table") and prevExpect.token or nil
                local prevGamOnly = (type(prevExpect) == "table") and prevExpect.expectedGamBytes or nil
                local prevSavOnly = (type(prevExpect) == "table") and prevExpect.expectedSavBytes or nil
                local curIsForeign = CBRIRN._dirExists(cur)
                    and not _isOurOrPartialMockDir(cur, pending.token, pending.expectedGamBytes, pending.expectedSavBytes, pending)
                    and not _isOurOrPartialMockDir(cur, origCurTok, origCurGam, origCurSav, nil)
                if curIsForeign then
                    keepPrevBak = false
                elseif not _isJournalSuperseded() and _verifyRunLockHeld(profile.runId)
                    and _isOurOrPartialMockDir(prev, prevTokOnly, prevGamOnly, prevSavOnly, prevExpect) then
                    if hadPrev and prevWasValid then
                        _removeDir(prev)
                        if CBRIRN._copyDirOverride(prevBak, prev) and CBRIRN._dirExists(prev) then
                            keepPrevBak = false
                        else
                            CBRIRN._state.storageWritable = false
                        end
                    else
                        if _removeDir(prev) or not CBRIRN._dirExists(prev) then
                            keepPrevBak = false
                        else
                            CBRIRN._state.storageWritable = false
                        end
                    end
                elseif _isJournalSuperseded() and CBRIRN._dirExists(prev) then
                    keepPrevBak = false
                else
                    CBRIRN._state.storageWritable = false
                end
            end
            if hadPrev and prevWasValid and not keepPrevBak then _removeDir(prevBak) end
            if hadCur and curWasValid and not keepCurBak then _removeDir(curBak) end
            if hadCh and chWasValid and chBak and not keepChBak then _removeDir(chBak) end
            profile.stagedSnapshotSeq = nil
            profile.stagedCheckpointToken = nil
            _setRetryBackoff()
            return false
        end
        if hadPrev and prevWasValid then _removeDir(prevBak) end
        if hadCur and curWasValid then _removeDir(curBak) end
        if hadCh and chWasValid and chBak then _removeDir(chBak) end
    else
        local curOldLeaf = "interval-cur." .. opTag .. ".old"
        local curOld = backupRoot .. s .. curOldLeaf
        local prevStagingLeaf = curIsCommitted and ("interval-prev." .. opTag .. ".staging") or nil
        local prevStaging = prevStagingLeaf and (backupRoot .. s .. prevStagingLeaf) or nil
        local prevExpect = nil
        if curIsCommitted then
            prevExpect = { token = origCurTok, prevCommittedToken = origCurPrevTok, expectedGamBytes = origCurGam, expectedSavBytes = origCurSav }
            if not _stageAndVerifyBackup(profile.runId, cur, prevStaging, prevExpect) then
                _removeDir(curStaging)
                if chStaging then _removeDir(chStaging) end
                profile.stagedSnapshotSeq = nil
                profile.stagedCheckpointToken = nil
                _setRetryBackoff()
                return false
            end
        end
        local curMovedOld = false
        local movedStagingToCur = false
        local movedPrevStagingToPrev = false
        local movedChStagingToDst = false
        local txnPath = backupRoot .. s .. ".rot_txn.json"
        local txnWritten = CBRIRN.WriteFileAtomic(txnPath, CBRIRN.EncodeJson({
            schema = 2,
            runId = profile.runId,
            prevSeq = tonumber(pending.prevSeq) or 0,
            pendingSeq = tonumber(pending.pendingSeq) or 0,
            pendingToken = tostring(pending.token or ""),
            prevAllowedToken = tostring(pending.prevCommittedToken or ""),
            hadCur = hadCur,
            curWasValid = (curWasValid == true),
            curWasCommitted = (curIsCommitted == true),
            origCurToken = tostring(origCurTok or ""),
            origCurPrevToken = tostring(origCurPrevTok or ""),
            hadPrev = hadPrev,
            prevWasValid = (prevWasValid == true),
            origPrevToken = tostring(origPrevTok or ""),
            origPrevPrevToken = tostring(origPrevPrevTok or ""),
            hadCh = hadCh,
            chWasValid = (chWasValid == true),
            origChToken = tostring(origChTok or ""),
            origChPrevToken = tostring(origChPrevTok or ""),
            curOld = curOldLeaf,
            prevOld = prevOldLeaf,
            chDst = chDstLeaf or "",
            chOld = chOldLeaf or "",
            curStaging = curStagingLeaf,
            prevStaging = prevStagingLeaf or "",
            chStaging = chStagingLeaf or "",
        }), true)
        if not txnWritten then
            _removeDir(curStaging)
            if prevStaging then _removeDir(prevStaging) end
            if chStaging then _removeDir(chStaging) end
            profile.stagedSnapshotSeq = nil
            profile.stagedCheckpointToken = nil
            _setRetryBackoff()
            return false
        end
        -- Step A: swap curStaging -> cur (retaining curOld for recovery).
        if hadCur then
            if not _verifyRunLockHeld(profile.runId) then
                promoted = false
            else
                _removeDir(curOld)
                if not _moveDir(cur, curOld) then
                    promoted = false
                else
                    curMovedOld = true
                end
            end
        end
        if promoted then
            if not _verifyRunLockHeld(profile.runId) or not _moveDir(curStaging, cur) then
                if curMovedOld and not CBRIRN._dirExists(cur) then
                    if _moveDir(curOld, cur) then curMovedOld = false end
                end
                promoted = false
            else
                movedStagingToCur = true
            end
        end
        -- Step B: swap prevStaging -> prev (only when cur held the committed backup).
        if promoted and curIsCommitted then
            if hadPrev then
                if not _verifyRunLockHeld(profile.runId) then
                    promoted = false
                else
                    _removeDir(prevOld)
                    if not _moveDir(prev, prevOld) then
                        promoted = false
                    else
                        movedPrevOld = true
                    end
                end
            end
            if promoted then
                if not _verifyRunLockHeld(profile.runId) or not _moveDir(prevStaging, prev) then
                    if movedPrevOld and not CBRIRN._dirExists(prev) then
                        if _moveDir(prevOld, prev) then movedPrevOld = false end
                    end
                    promoted = false
                else
                    movedPrevStagingToPrev = true
                end
            end
        end
        -- Step C: swap chStaging -> chDst (when chapter backup is needed).
        if promoted and needChapter then
            if hadCh then
                if not _verifyRunLockHeld(profile.runId) then
                    promoted = false
                else
                    _removeDir(chOld)
                    if not _moveDir(chDst, chOld) then
                        promoted = false
                    else
                        chMovedOld = true
                    end
                end
            end
            if promoted then
                if not _verifyRunLockHeld(profile.runId) or not _moveDir(chStaging, chDst) then
                    if chMovedOld and not CBRIRN._dirExists(chDst) then
                        if _moveDir(chOld, chDst) then chMovedOld = false end
                    end
                    promoted = false
                else
                    movedChStagingToDst = true
                end
            end
        end
        local function _inspectDirOwnership(dirPath, expTbl)
            if _hasIncompleteRestoreMarker(dirPath) then
                return "unreadable_or_missing", "present_invalid"
            end
            local prevTok = expTbl and expTbl.prevCommittedToken or nil
            if type(CBRIRN._saveSignatureOverride) == "function" then
                local sig = CBRIRN._saveSignatureOverride(dirPath)
                if sig == nil then return "unreadable_or_missing", "missing" end
                if _gamBelongsToAnotherRun(dirPath, profile.runId, expTbl and expTbl.token, expTbl and expTbl.pendingSeq, nil, prevTok) then
                    return "foreign", "valid"
                end
                return "ours", "valid"
            end
            -- Read GAM and SAV exactly once so a transient read failure during ownership verification
            -- can never fall through to a second read that misclassifies or clears recovery markers.
            local gData, gOk = _readGamBytes(dirPath)
            if not gOk then return "unreadable_or_missing", "read_error" end
            local sData, sOk = _readSavBytes(dirPath)
            if not sOk then return "unreadable_or_missing", "read_error" end
            if gData == nil and sData == nil then
                if type(CBRIRN._dirExistsOverride) == "function" and CBRIRN._dirExistsOverride(dirPath) == true then
                    return "unreadable_or_missing", "present_invalid"
                end
                return "unreadable_or_missing", "missing"
            end
            if type(gData) ~= "string" or type(sData) ~= "string" then
                return "unreadable_or_missing", "present_invalid"
            end
            if not CBRIRN._validateGamBytes(gData) or not CBRIRN._validateSavBytes(sData) then
                return "unreadable_or_missing", "present_invalid"
            end
            if _gamBelongsToAnotherRun(dirPath, profile.runId, expTbl and expTbl.token, expTbl and expTbl.pendingSeq, gData, prevTok) then
                return "foreign", "valid"
            end
            if expTbl and expTbl.token and expTbl.token ~= "" and expTbl.requireExactTok ~= false
                and not _hasCleanExpectedToken(gData, nil, expTbl.token, prevTok) then
                return "foreign", "valid"
            end
            if expTbl and expTbl.expectedGamBytes ~= nil and gData ~= expTbl.expectedGamBytes then
                return "foreign", "valid"
            end
            if expTbl and expTbl.expectedSavBytes ~= nil and sData ~= expTbl.expectedSavBytes then
                return "foreign", "valid"
            end
            if expTbl and (expTbl.expectedGamHash ~= nil or expTbl.expectedSavHash ~= nil) then
                local gHash = string.format("%d:%.0f", #gData, _hashBytes(gData))
                local sHash = string.format("%d:%.0f", #sData, _hashBytes(sData))
                if expTbl.expectedGamHash and gHash ~= expTbl.expectedGamHash then
                    return "foreign", "valid"
                end
                if expTbl.expectedSavHash and sHash ~= expTbl.expectedSavHash then
                    return "foreign", "valid"
                end
            end
            return "ours", "valid"
        end
        local function _restoreDirFromOld(targetDir, oldDir, hasOld, expTbl, rbTrashPath)
            local own, targetDs = _inspectDirOwnership(targetDir, expTbl)
            if own == "foreign" then
                return true, false
            end
            if own == "unreadable_or_missing" then
                if targetDs == "read_error" then
                    CBRIRN._state.storageWritable = false
                    return false, (hasOld == true)
                end
                if targetDs == "present_invalid" then
                    if not _removeDir(targetDir) or _dirState(targetDir) ~= "missing" then
                        CBRIRN._state.storageWritable = false
                        return false, (hasOld == true)
                    end
                    targetDs = "missing"
                end
            end
            if own == "ours" then
                local rbTrash = rbTrashPath or (targetDir .. "." .. opTag .. ".rb")
                _removeDir(rbTrash)
                if _moveDir(targetDir, rbTrash) then
                    local trashOwn = _inspectDirOwnership(rbTrash, expTbl)
                    if trashOwn == "foreign" then
                        _moveDir(rbTrash, targetDir)
                        return true, false
                    elseif trashOwn == "unreadable_or_missing" then
                        if _dirState(targetDir) == "missing" then
                            _moveDir(rbTrash, targetDir)
                        end
                        CBRIRN._state.storageWritable = false
                        return false, (hasOld == true)
                    end
                    if not _removeDir(rbTrash) and _dirState(rbTrash) ~= "missing" then
                        CBRIRN._state.storageWritable = false
                    end
                elseif hasOld then
                    if _copyBackupFilesFallback(oldDir, targetDir) then
                        if _verifyCopiedBackupDir(targetDir, profile.runId, nil)
                            and _inspectDirOwnership(targetDir, expTbl) ~= "ours" then
                            return true, false
                        end
                    end
                    CBRIRN._state.storageWritable = false
                    return false, true
                elseif not hasOld then
                    if not _removeDir(targetDir) and _dirState(targetDir) ~= "missing" then
                        CBRIRN._state.storageWritable = false
                        return false, true
                    end
                    return true, false
                end
                targetDs = _dirState(targetDir)
            end
            if hasOld then
                if targetDs == "missing" then
                    if _moveDir(oldDir, targetDir) then
                        return true, false
                    end
                    if _copyBackupFilesFallback(oldDir, targetDir) then
                        return true, false
                    end
                end
                CBRIRN._state.storageWritable = false
                return false, true
            end
            return true, false
        end
        local function _rollbackRealPromotion()
            local okCh, okCur, okPrev = true, true, true
            local keepChOld, keepCurOld, keepPrevOld = chMovedOld, curMovedOld, movedPrevOld
            if movedChStagingToDst then
                if chWasValid then
                    okCh, keepChOld = _restoreDirFromOld(chDst, chOld, chMovedOld, pending, chStaging)
                else
                    okCh = _restoreDirFromOld(chDst, nil, false, pending, chStaging)
                    keepChOld = false
                end
            elseif chMovedOld then
                if not chWasValid then
                    keepChOld = false
                elseif _inspectDirOwnership(chDst, pending) == "foreign"
                    or (_isJournalSuperseded() and _dirState(chDst) == "valid") then
                    keepChOld = false
                elseif not _isJournalSuperseded() and (_moveDir(chOld, chDst) or _copyBackupFilesFallback(chOld, chDst)) then
                    keepChOld = false
                else
                    keepChOld = true
                    CBRIRN._state.storageWritable = false
                end
            end
            if movedStagingToCur then
                if curWasValid then
                    okCur, keepCurOld = _restoreDirFromOld(cur, curOld, curMovedOld, pending, curStaging)
                else
                    okCur = _restoreDirFromOld(cur, nil, false, pending, curStaging)
                    keepCurOld = false
                end
            elseif curMovedOld then
                if not curWasValid then
                    keepCurOld = false
                elseif _inspectDirOwnership(cur, pending) == "foreign"
                    or (_isJournalSuperseded() and _dirState(cur) == "valid") then
                    keepCurOld = false
                elseif not _isJournalSuperseded() and (_moveDir(curOld, cur) or _copyBackupFilesFallback(curOld, cur)) then
                    keepCurOld = false
                else
                    keepCurOld = true
                    CBRIRN._state.storageWritable = false
                end
            end
            if movedPrevStagingToPrev then
                local curOwnP = _inspectDirOwnership(cur, pending)
                local curOwnPrev = _inspectDirOwnership(cur, prevExpect)
                local curForeign = (curOwnP == "foreign" and curOwnPrev == "foreign")
                if curForeign then
                    keepPrevOld = false
                elseif not _isJournalSuperseded() then
                    if prevWasValid then
                        okPrev, keepPrevOld = _restoreDirFromOld(prev, prevOld, movedPrevOld, prevExpect, prevStaging)
                    else
                        okPrev = _restoreDirFromOld(prev, nil, false, prevExpect, prevStaging)
                        keepPrevOld = false
                    end
                elseif _dirState(prev) == "valid" then
                    keepPrevOld = false
                else
                    keepPrevOld = (movedPrevOld and prevWasValid)
                    CBRIRN._state.storageWritable = false
                end
            elseif movedPrevOld then
                if not prevWasValid then
                    keepPrevOld = false
                elseif _inspectDirOwnership(prev, prevExpect) == "foreign"
                    or (_isJournalSuperseded() and _dirState(prev) == "valid") then
                    keepPrevOld = false
                elseif not _isJournalSuperseded() and (_moveDir(prevOld, prev) or _copyBackupFilesFallback(prevOld, prev)) then
                    keepPrevOld = false
                else
                    keepPrevOld = true
                    CBRIRN._state.storageWritable = false
                end
            end
            local rbClean = (okCh ~= false) and (okCur ~= false) and (okPrev ~= false)
            local function _rmRb(d)
                if not d then return end
                if _dirState(d) == "missing" then return end
                if not _removeDir(d) or _dirState(d) ~= "missing" then
                    rbClean = false
                end
            end
            _rmRb(curStaging)
            if prevStaging then _rmRb(prevStaging) end
            if chStaging then _rmRb(chStaging) end
            if curMovedOld and not keepCurOld then _rmRb(curOld) end
            if movedPrevOld and not keepPrevOld then _rmRb(prevOld) end
            if chMovedOld and chOld and not keepChOld then _rmRb(chOld) end
            if rbClean and not keepCurOld and not keepPrevOld and not keepChOld then
                if not _removeFile(txnPath) then
                    CBRIRN._state.storageWritable = false
                end
            elseif not rbClean then
                CBRIRN._state.storageWritable = false
            end
        end
        if not promoted then
            _rollbackRealPromotion()
            profile.stagedSnapshotSeq = nil
            profile.stagedCheckpointToken = nil
            _setRetryBackoff()
            return false
        end
        local okSave, saveErr = CBRIRN.SaveJournal(jNew, false, false, pending.prevSeq)
        if not okSave then
            _rollbackRealPromotion()
            profile.stagedSnapshotSeq = nil
            profile.stagedCheckpointToken = nil
            _setRetryBackoff()
            return false
        end
        local postClean = true
        if curMovedOld and _dirState(curOld) ~= "missing" and (not _removeDir(curOld) or _dirState(curOld) ~= "missing") then postClean = false end
        if movedPrevOld and _dirState(prevOld) ~= "missing" and (not _removeDir(prevOld) or _dirState(prevOld) ~= "missing") then postClean = false end
        if prevStaging and _dirState(prevStaging) ~= "missing" and (not _removeDir(prevStaging) or _dirState(prevStaging) ~= "missing") then postClean = false end
        if chMovedOld and chOld and _dirState(chOld) ~= "missing" and (not _removeDir(chOld) or _dirState(chOld) ~= "missing") then postClean = false end
        if postClean then
            if not _removeFile(txnPath) then
                CBRIRN._state.storageWritable = false
            end
        else
            CBRIRN._state.storageWritable = false
        end
    end

    local committedJ = CBRIRN._state.journal
    local committedSeq = (type(committedJ) == "table" and tonumber(committedJ.activeSnapshotSeq)) or pending.pendingSeq
    local committedTok = (type(committedJ) == "table" and type(committedJ.committedToken) == "string" and committedJ.committedToken ~= "")
        and committedJ.committedToken or pending.token
    profile.activeSnapshotSeq = committedSeq
    profile.committedCheckpointToken = committedTok
    profile._loadedWorldSeq = committedSeq
    profile._loadedWorldToken = committedTok
    profile._freshNewRun = false
    profile._initialLoadSeq = nil
    CBRIRN._state.authorizedJournalSeq = committedSeq
    CBRIRN._state.authorizedJournalToken = committedTok
    CBRIRN._state.staleSessionFenced = false
    CBRIRN._state.fencedAtJournalSeq = nil
    if type(committedJ) == "table" then
        _syncProfileFromCommittedJournal(profile, committedJ)
    end
    profile.stagedSnapshotSeq = nil
    profile.stagedCheckpointToken = nil
    if chapter > 0 then
        CBRIRN._state.lastChapter = chapter
        CBRIRN._state.checkedChapterDir = chapter
    end
    if pending.areaRes and pending.areaRes ~= "" then CBRIRN._state.lastArea = pending.areaRes end
    if _areAllQuickSaveSlotsHealthy() then
        CBRIRN._state.saveSlotUnreadable = false
        CBRIRN._state.storageWritable = true
    else
        CBRIRN._state.saveSlotUnreadable = true
        CBRIRN._state.storageWritable = false
    end
    CBRIRN._state.lastIntervalEpoch = _nowEpoch()
    CBRIRN._state.retryBackoffUntil = 0
    CBRIRN._state.retryBackoffEpoch = nil
    CBRIRN._state.retryBackoffTick = nil
    return true
    end
    local okCall, res = pcall(_commitLocked)
    _releaseRunLock(profile.runId)
    if not okCall then
        profile.stagedSnapshotSeq = nil
        profile.stagedCheckpointToken = nil
        _setRetryBackoff()
        return false
    end
    return res == true
end

-- Request a real engine save, await completion, verify run ownership, then rotate backups.
function CBRIRN.RequestCheckpoint(profile, reason, chapter, areaRes)
    if type(profile) ~= "table" or not profile.runId or profile.runId == "" then return false end
    if (tonumber(profile.ironman) or 0) ~= 1 then return false end
    if not CBRIRN.IsStorageAvailable() then return false end
    local st = CBRIRN._state
    if st.journalQuarantined and st.quarantineRunId == profile.runId then return false end
    if st.staleSessionFenced == true then return false end
    if st.pendingCheckpoint ~= nil then return false end
    local j = _ensureJournal(profile, true)
    if not j then return false end
    if not _reconcileBackupRotation(profile.runId) then
        _setRetryBackoff()
        return false
    end

    -- Atomically reserve monotonic seq + nonce in <runId>.json under the run lock BEFORE issuing the save
    -- so concurrent checkpoint requests or restarts never reuse the same checkpoint token.
    local jPre = _cloneJournal(j)
    local nonceOpts = {
        allocateCheckpointNonce = true,
        profileSeq = tonumber(profile.activeSnapshotSeq) or 0,
        requireWorldContinuity = (profile._importedFromSave == true or profile._loadedWorldSeq ~= nil or st.authorizedJournalSeq ~= nil),
        loadedWorldSeq = (profile._loadedWorldSeq ~= nil) and (tonumber(profile._loadedWorldSeq) or 0) or (tonumber(profile.activeSnapshotSeq) or 0),
        loadedWorldToken = (profile._loadedWorldToken ~= nil and profile._loadedWorldToken ~= "") and profile._loadedWorldToken or profile.committedCheckpointToken,
        authorizedJournalSeq = st.authorizedJournalSeq,
        authorizedJournalToken = st.authorizedJournalToken,
        importedFromSave = (profile._importedFromSave == true),
    }
    local okNonce, nonceErr = CBRIRN.SaveJournal(jPre, false, false, nil, false, nonceOpts)
    if not okNonce or nonceOpts.outPrevSeq == nil or nonceOpts.outNonce == nil then
        if nonceErr == "stale_world" then
            local fSeq = tonumber(nonceOpts.outDiskSeq) or (tonumber(st.journal and st.journal.activeSnapshotSeq) or 0)
            if not (st.staleSessionFenced == true and st.fencedAtJournalSeq == fSeq) then
                CBRIRN.UpdateCounters(profile, { emergencyReloads = 1 })
                st.staleSessionFenced = true
                st.fencedAtJournalSeq = fSeq
            end
        end
        _setRetryBackoff()
        return false
    end
    local prevSeq = nonceOpts.outPrevSeq
    local pendingSeq = prevSeq + 1
    local nextNonce = nonceOpts.outNonce
    st.tokenNonce = nextNonce
    local token = string.format("<CEBGTOK:%s#%d#%d>", tostring(profile.runId), pendingSeq, nextNonce)
    -- Determine the exact predecessor token serialized inside BALDUR.GAM alongside stagedCheckpointToken.
    local prevCommittedTok = nonceOpts.outPrevToken
    if type(profile.committedCheckpointToken) == "string" and profile.committedCheckpointToken ~= "" then
        local ptRun, ptSeq = _parseCheckpointToken(profile.committedCheckpointToken)
        if ptRun == profile.runId and ptSeq ~= nil and ptSeq <= prevSeq then
            prevCommittedTok = profile.committedCheckpointToken
        end
    end
    -- Stage sequence + exact delimited token separately so activeSnapshotSeq advances only after backup + journal commit.
    profile.stagedSnapshotSeq = pendingSeq
    profile.stagedCheckpointToken = token

    if type(CBRIRN._requestSaveOverride) == "function" then
        local ok, savedDir = pcall(CBRIRN._requestSaveOverride, profile, reason, chapter, areaRes, pendingSeq, token)
        if ok and type(savedDir) == "string" and savedDir ~= "" then
            local pending = {
                runId = profile.runId,
                reason = reason,
                chapter = chapter,
                areaRes = areaRes,
                prevSeq = prevSeq,
                pendingSeq = pendingSeq,
                token = token,
                prevCommittedToken = prevCommittedTok,
                overwroteSlot = true,
                startedEpoch = _nowEpoch(),
            }
            return _commitPendingBackup(profile, pending, savedDir)
        end
        profile.stagedSnapshotSeq = nil
        profile.stagedCheckpointToken = nil
        _setRetryBackoff()
        return false
    end

    local beforeParts = {}
    local beforeRaw = {}
    local beforeGamSet = {}
    local beforeSavSet = {}
    local beforeMeta = {}
    local beforeSeen = {}
    local cands, allListedOk = _quickSaveCandidateDirs()
    for _, cand in ipairs(cands) do
        beforeSeen[cand] = true
        beforeMeta[cand] = _saveDirMeta(cand)
        local base = _inspectSlotBaseline(cand)
        if not base.ok then
            st.saveSlotUnreadable = true
            st.storageWritable = false
            _markJournalWriteFailed()
            profile.stagedSnapshotSeq = nil
            profile.stagedCheckpointToken = nil
            _setRetryBackoff()
            return false
        end
        if base.raw then
            beforeRaw[cand] = { gam = base.raw.gam, sav = base.raw.sav }
            if base.raw.gam ~= nil then beforeGamSet[base.raw.gam] = true end
            if base.raw.sav ~= nil then beforeSavSet[base.raw.sav] = true end
        end
        if base.parts then
            beforeParts[cand] = { gam = base.parts.gam, sav = base.parts.sav }
        end
    end
    local triggered = false
    if (type(_G.worldScreen) == "table" or type(_G.worldScreen) == "userdata") and type(_G.worldScreen.OnQuickSaveButtonClick) == "function" then
        local origQS = _G._cbrirnOrigQuickSave or _G.worldScreen.OnQuickSaveButtonClick
        local prevQS = st._inInternalQuickSave
        local prevSv = st._inInternalSave
        st._inInternalQuickSave = true
        st._inInternalSave = true
        local ok, res = pcall(origQS, _G.worldScreen, false)
        st._inInternalQuickSave = prevQS
        st._inInternalSave = prevSv
        triggered = (ok == true and res ~= false)
        -- Never fall back to SaveGame(1) when native OnQuickSaveButtonClick explicitly failed/returned false.
    elseif type(_G.EEex_Action_ExecuteResponseStringOnAIBaseInstantly) == "function"
        and type(_G.CBRCHM) == "table" and type(_G.CBRCHM._getPlayer1) == "function" then
        local p1 = _G.CBRCHM._getPlayer1()
        if p1 then
            local ok, res = pcall(_G.EEex_Action_ExecuteResponseStringOnAIBaseInstantly, "SaveGame(1)", p1)
            triggered = (ok == true and res ~= false)
        end
    end
    if not triggered then
        profile.stagedSnapshotSeq = nil
        profile.stagedCheckpointToken = nil
        _setRetryBackoff()
        return false
    end
    st.pendingCheckpoint = {
        runId = profile.runId,
        reason = reason,
        chapter = tonumber(chapter) or 0,
        areaRes = areaRes or "",
        prevSeq = prevSeq,
        pendingSeq = pendingSeq,
        token = token,
        prevCommittedToken = prevCommittedTok,
        beforeParts = beforeParts,
        beforeRaw = beforeRaw,
        beforeGamSet = beforeGamSet,
        beforeSavSet = beforeSavSet,
        beforeMeta = beforeMeta,
        beforeSeen = beforeSeen,
        listingComplete = (allListedOk == true),
        startedEpoch = _nowEpoch(),
    }
    return true
end

local function _slotIsBaseQuickSave(dirPath)
    local name = dirPath:match("[^\\/]+$") or dirPath
    return name:match("[Qq][Uu][Ii][Cc][Kk]%-[Ss][Aa][Vv][Ee]$") ~= nil
end

function CBRIRN._pollPendingCheckpoint(profile, forceImmediate)
    local st = CBRIRN._state
    local pending = st.pendingCheckpoint
    if not pending then return end
    if not profile or pending.runId ~= profile.runId then
        st.pendingCheckpoint = nil
        if profile then
            profile.stagedSnapshotSeq = nil
            profile.stagedCheckpointToken = nil
        end
        return
    end
    local nowTick = (type(_G.CBRCHM) == "table" and type(_G.CBRCHM._getWorldTick) == "function")
        and _G.CBRCHM._getWorldTick() or nil
    local timedOutNow = ((_nowEpoch() - (pending.startedEpoch or 0)) >= CBRIRN.PENDING_TIMEOUT_SECONDS)
    if not forceImmediate and not timedOutNow and type(nowTick) == "number" and st.lastPollTick ~= nil
        and (nowTick - st.lastPollTick) >= 0 and (nowTick - st.lastPollTick) < 5 then
        return
    end
    st.lastPollTick = nowTick

    local beforeParts = type(pending.beforeParts) == "table" and pending.beforeParts or {}
    local beforeRaw = type(pending.beforeRaw) == "table" and pending.beforeRaw or beforeParts
    local beforeGamSet = type(pending.beforeGamSet) == "table" and pending.beforeGamSet or {}
    local beforeSavSet = type(pending.beforeSavSet) == "table" and pending.beforeSavSet or {}
    local beforeMeta = type(pending.beforeMeta) == "table" and pending.beforeMeta or {}
    local cands = _quickSaveCandidateDirs()
    local function _expirePendingIfTimedOut()
        if (_nowEpoch() - (pending.startedEpoch or 0)) >= CBRIRN.PENDING_TIMEOUT_SECONDS then
            st.pendingCheckpoint = nil
            profile.stagedSnapshotSeq = nil
            profile.stagedCheckpointToken = nil
            profile.manualSaveFallbackUsed = 1
            local diskJ, diskSt = CBRIRN.LoadJournal(profile.runId)
            local srcJ = (diskSt == "ok" and type(diskJ) == "table") and diskJ
                or ((type(st.journal) == "table" and st.journal.runId == profile.runId) and st.journal or nil)
            if srcJ then
                local jClone = _cloneJournal(srcJ)
                jClone.manualSaveFallbackUsed = 1
                pcall(CBRIRN.SaveJournal, jClone)
            end
            st.saveSlotUnreadable = true
            st.storageWritable = false
            _setRetryBackoff()
            _armQuitWithoutSave("Ironman checkpoint timed out; manual saving is temporarily unlocked. Press Quit again within 15 seconds to quit without saving.")
            return true
        end
        return false
    end

    local anySlotMentionsExpectedTok = false
    for _, cand in ipairs(cands) do
        local slotTok = nil
        if type(CBRIRN._slotTokenOverride) == "function" then
            local okT, tv = pcall(CBRIRN._slotTokenOverride, cand)
            if okT and type(tv) == "string" then slotTok = tv end
        end
        if type(CBRIRN._saveSignatureOverride) ~= "function" then
            local rawGam, readOk = _readGamBytes(cand)
            if not readOk then
                _expirePendingIfTimedOut()
                return
            end
            if _mentionsExpectedToken(rawGam, slotTok, pending.token) then
                anySlotMentionsExpectedTok = true
                break
            end
        elseif _mentionsExpectedToken(nil, slotTok, pending.token) then
            anySlotMentionsExpectedTok = true
            break
        end
    end
    local changed = {}
    for _, cand in ipairs(cands) do
        local prevMeta = beforeMeta[cand]
        local curMeta = (not forceImmediate and prevMeta ~= nil) and _saveDirMeta(cand) or nil
        if not forceImmediate and prevMeta ~= nil and curMeta == prevMeta then
            -- Fast path: unchanged size + Win32 ftLastWriteTime skips hashing 1 MiB files.
        else
            local curParts = _saveFileSignatureParts(cand)
            local prevRaw = beforeRaw[cand]
            local prevParts = beforeParts[cand]
            -- Require BOTH BALDUR.GAM and BALDUR.SAV to change on an existing slot
            -- (including slots whose baseline GAM was incomplete/invalid while SAV existed).
            local ready = false
            if curParts and CBRIRN._dirExists(cand) then
                if prevRaw == nil then
                    ready = (curParts.gam ~= nil and curParts.sav ~= nil)
                else
                    ready = (prevRaw.gam == nil or curParts.gam ~= prevRaw.gam)
                        and (prevRaw.sav == nil or curParts.sav ~= prevRaw.sav)
                end
            end
            if ready then
                local slotTok = nil
                if type(CBRIRN._slotTokenOverride) == "function" then
                    local okT, tv = pcall(CBRIRN._slotTokenOverride, cand)
                    if okT and type(tv) == "string" then slotTok = tv end
                end
                local gamBytes = curParts.gamBytes
                local exactTok = _hasCleanExpectedToken(gamBytes, slotTok, pending.token, pending.prevCommittedToken)
                local rotatedPreExisting = (curParts.gam ~= nil and beforeGamSet[curParts.gam] == true)
                    or (curParts.sav ~= nil and beforeSavSet[curParts.sav] == true)
                local skipUnlisted = (prevParts == nil and prevRaw == nil and not pending.listingComplete and not exactTok and _readRunMarker(cand) ~= profile.runId)
                local missingExpectedTok = (gamBytes ~= nil and pending.token ~= nil and pending.token ~= "" and gamBytes:find("CEBG_RunProfile", 1, true) ~= nil and not exactTok)
                local foreign = rotatedPreExisting or skipUnlisted or missingExpectedTok or _gamBelongsToAnotherRun(cand, profile.runId, pending.token, pending.pendingSeq, gamBytes, pending.prevCommittedToken)
                if not foreign then
                    local gameTime = (gamBytes ~= nil and #gamBytes >= 12) and (_readU32LE(gamBytes, 9) or 0) or 0
                    changed[#changed + 1] = {
                        dir = cand,
                        overwrote = (prevParts ~= nil or prevRaw ~= nil),
                        exactTok = exactTok,
                        gamHash = curParts.gam,
                        savHash = curParts.sav,
                        mtime = _saveDirMtime(cand),
                        gameTime = gameTime,
                        isBase = _slotIsBaseQuickSave(cand),
                    }
                end
            end
        end
    end

    local allowUntaggedFallback = (type(CBRIRN._saveSignatureOverride) == "function" and type(CBRIRN._slotTokenOverride) ~= "function")
    local chosen = nil
    if #changed > 0 then
        for _, item in ipairs(changed) do
            if item.exactTok then
                chosen = item
                break
            end
        end
        if not chosen and allowUntaggedFallback and not anySlotMentionsExpectedTok then
            chosen = changed[1]
            for i = 2, #changed do
                local c = changed[i]
                local cBetter = false
                if (c.mtime or 0) ~= (chosen.mtime or 0) then
                    cBetter = (c.mtime or 0) > (chosen.mtime or 0)
                elseif (c.gameTime or 0) ~= (chosen.gameTime or 0) then
                    cBetter = (c.gameTime or 0) > (chosen.gameTime or 0)
                elseif c.isBase ~= chosen.isBase then
                    cBetter = c.isBase == true
                else
                    cBetter = c.dir > chosen.dir
                end
                if cBetter then chosen = c end
            end
        end
    end

    if chosen then
        st.pendingCheckpoint = nil
        pending.overwroteSlot = chosen.overwrote
        pending.expectedGamHash = chosen.gamHash
        pending.expectedSavHash = chosen.savHash
        pending.requireExactTok = (type(CBRIRN._saveSignatureOverride) ~= "function") or (chosen.exactTok == true)
        local committedOk = _commitPendingBackup(profile, pending, chosen.dir)
        if committedOk then
            _fireDeferredQuitIfCommitted(pending.pendingSeq)
        else
            _armQuitWithoutSave()
        end
        return
    end
    _expirePendingIfTimedOut()
end

function CBRIRN.OnCheckpoint(profile, chapter, areaRes)
    if (tonumber(profile and profile.ironman) or 0) ~= 1 then return false end
    return CBRIRN.RequestCheckpoint(profile, "checkpoint", chapter, areaRes)
end

function CBRIRN.OnTick(profile, inCombat, p0Dead, chapter, areaRes)
    if type(profile) ~= "table" or not profile.runId or profile.runId == "" then return end
    local st = CBRIRN._state
    local isIronman = (tonumber(profile.ironman) or 0) == 1
    local nowTick = (type(_G.CBRCHM) == "table" and type(_G.CBRCHM._getWorldTick) == "function")
        and _G.CBRCHM._getWorldTick() or nil
    local nowEpoch = _nowEpoch()

    -- Always record Player1 death edges even while journal is quarantined or backed off.
    if p0Dead and not st.deathRecorded then
        st.deathRecorded = true
        CBRIRN.UpdateCounters(profile, { deaths = 1 })
    elseif not p0Dead and st.deathRecorded then
        st.deathRecorded = false
    end

    -- Retry quarantined journal reads periodically without ever clobbering disk.
    if st.journalQuarantined and st.quarantineRunId == profile.runId then
        local tickDue = (type(nowTick) == "number" and (st.lastQuarantineCheckTick == nil or (nowTick - st.lastQuarantineCheckTick) >= 75))
        local epochDue = (st.lastQuarantineCheckEpoch == nil or (nowEpoch - st.lastQuarantineCheckEpoch) >= 5)
        if tickDue or epochDue then
            st.lastQuarantineCheckTick = nowTick
            st.lastQuarantineCheckEpoch = nowEpoch
            local loaded, status = CBRIRN.LoadJournal(profile.runId)
            if status == "ok" and type(loaded) == "table" then
                st.journalQuarantined = false
                st.quarantineRunId = nil
                st.loadedCheckedForRun = nil
                st.journal = loaded
                st.persistedDirtyCombat = (tonumber(loaded.dirtyCombat) or 0) ~= 0 and 1 or 0
                -- Fall through into SyncOnLoad(profile) below so counters & reloads reconcile immediately.
            elseif status == "missing" and not (st.hadCommittedJournal and st.hadCommittedJournal[profile.runId]) then
                st.journalQuarantined = false
                st.quarantineRunId = nil
                st.loadedCheckedForRun = nil
                -- Fall through into SyncOnLoad(profile) to retry initial journal creation safely.
            else
                return
            end
        else
            return
        end
    end

    if isIronman and not st.journalQuarantined and _isJournalWriteBackedOff()
        and (st.journal == nil or st.loadedCheckedForRun ~= profile.runId or _hasPendingDeltas(profile.runId, profile, st.journal)) then
        return
    end
    local j = CBRIRN.SyncOnLoad(profile)
    if not j then return end

    if isIronman and st.storageWritable == false and not _isJournalWriteBackedOff() then
        local tickDue = (type(nowTick) == "number" and (st.lastWriteProbeTick == nil or (nowTick - st.lastWriteProbeTick) >= 75))
        local epochDue = (st.lastWriteProbeEpoch == nil or (nowEpoch - st.lastWriteProbeEpoch) >= 5)
        if tickDue or epochDue then
            st.lastWriteProbeTick = nowTick
            st.lastWriteProbeEpoch = nowEpoch
            CBRIRN.VerifyStorageWritable(profile)
            j = st.journal or j
        end
    end

    if isIronman and st.pendingCheckpoint ~= nil then
        CBRIRN._pollPendingCheckpoint(profile, false)
    end

    -- Re-fetch authoritative journal AFTER _pollPendingCheckpoint so any sequence/chapter commit is preserved.
    j = st.journal
    if not j then return end

    -- Periodically re-check journal for active/expired foreign combat leases (including newly appearing peers).
    if isIronman and not _isJournalWriteBackedOff() then
        if st.lastLeaseCheckEpoch == nil or (nowEpoch - st.lastLeaseCheckEpoch) >= 5 then
            st.lastLeaseCheckEpoch = nowEpoch
            local freshJ, freshSt = CBRIRN.LoadJournal(profile.runId)
            if freshSt == "ok" and type(freshJ) == "table" then
                local fCS = _normalizeCombatSessions(freshJ)
                local fHB = (type(freshJ.combatHeartbeats) == "table") and freshJ.combatHeartbeats or {}
                local clearSnap = {}
                local myTag = CBRIRN._sessionSalt
                st.foreignCombatWatch = (type(st.foreignCombatWatch) == "table") and st.foreignCombatWatch or {}
                for ck, _ in pairs(st.foreignCombatWatch) do
                    local cv = tonumber(fCS[ck]) or 0
                    if (cv % 2) ~= 1 then
                        st.foreignCombatWatch[ck] = nil
                    end
                end
                for ck, cv in pairs(fCS) do
                    if (cv % 2) == 1 and ck ~= myTag then
                        local hb = tonumber(fHB[ck]) or 0
                        if ck == "_legacy" or hb == 0 or (nowEpoch - hb) >= CBRIRN.COMBAT_LEASE_SECONDS then
                            clearSnap[ck] = { seq = cv, hb = hb }
                        else
                            st.foreignCombatWatch[ck] = { seq = cv, hb = hb }
                        end
                    end
                end
                if next(clearSnap) ~= nil then
                    -- Apply lease-expiry charge atomically inside the run lock after re-checking heartbeats (P2-02).
                    local jClone = _cloneJournal(freshJ)
                    jClone.dirtyCombat = (inCombat and true or false) and 1 or 0
                    if CBRIRN.SaveJournal(jClone, false, false, nil, false, {
                        clearCombatSnapshot = clearSnap,
                        applyLeaseReloadInLock = true,
                        reassertOwnerTag = (inCombat and true or false) and myTag or nil,
                    }) then
                        local afterCS = type(st.journal) == "table" and _normalizeCombatSessions(st.journal) or {}
                        for ck, _ in pairs(clearSnap) do
                            if (tonumber(afterCS[ck]) or 0) % 2 ~= 1 then
                                st.foreignCombatWatch[ck] = nil
                            end
                        end
                        _syncProfileFromCommittedJournal(profile, st.journal)
                        j = st.journal
                    end
                end
            end
        end
    end

    local combatBool = inCombat and true or false
    if isIronman then
        local transition = (st.inCombat ~= combatBool)
        st.inCombat = combatBool
        local myTag = CBRIRN._sessionSalt
        local curCS = (type(j.combatSessions) == "table") and j.combatSessions or {}
        local mySeq = tonumber(curCS[myTag]) or 0
        local myIsOdd = ((mySeq % 2) == 1)
        if combatBool then
            st.ownCombatDirty = true
            local curHB = (type(j.combatHeartbeats) == "table") and j.combatHeartbeats or {}
            local hbAge = nowEpoch - (tonumber(curHB[myTag]) or 0)
            local hbDue = (hbAge >= 5) or (tonumber(curHB[myTag]) or 0) == 0
            if (not myIsOdd) or ((tonumber(j.dirtyCombat) or 0) == 0) or hbDue then
                local retryDue = (not _isJournalWriteBackedOff()) and (transition
                    or hbDue
                    or (type(nowTick) == "number" and st.lastDirtyRetryTick ~= nil and (nowTick - st.lastDirtyRetryTick) >= 75)
                    or (st.lastDirtyRetryEpoch ~= nil and (nowEpoch - st.lastDirtyRetryEpoch) >= 5)
                    or (st.lastDirtyRetryTick == nil and st.lastDirtyRetryEpoch == nil))
                if retryDue then
                    st.lastDirtyRetryTick = nowTick
                    st.lastDirtyRetryEpoch = nowEpoch
                    local freshJ, freshSt = CBRIRN.LoadJournal(profile.runId)
                    if freshSt == "ok" and type(freshJ) == "table" then
                        j = freshJ
                    end
                    local jClone = _cloneJournal(j)
                    jClone.combatSessions = _normalizeCombatSessions(jClone)
                    jClone.combatHeartbeats = _newJsonObj(jClone.combatHeartbeats)
                    local curMy = tonumber(jClone.combatSessions[myTag]) or 0
                    if (curMy % 2) == 0 then
                        jClone.combatSessions[myTag] = curMy + 1
                    end
                    jClone.combatHeartbeats[myTag] = nowEpoch
                    jClone.dirtyCombat = 1
                    if CBRIRN.SaveJournal(jClone) then
                        st.persistedDirtyCombat = (tonumber(st.journal and st.journal.dirtyCombat) or 0) ~= 0 and 1 or 0
                        j = st.journal
                    end
                end
            end
        elseif st.ownCombatDirty == true or myIsOdd then
            local retryDue = (not _isJournalWriteBackedOff()) and (transition
                or (type(nowTick) == "number" and st.lastDirtyRetryTick ~= nil and (nowTick - st.lastDirtyRetryTick) >= 75)
                or (st.lastDirtyRetryEpoch ~= nil and (nowEpoch - st.lastDirtyRetryEpoch) >= 5)
                or (st.lastDirtyRetryTick == nil and st.lastDirtyRetryEpoch == nil))
            if retryDue then
                st.lastDirtyRetryTick = nowTick
                st.lastDirtyRetryEpoch = nowEpoch
                local jClone = _cloneJournal(j)
                jClone.combatSessions = _normalizeCombatSessions(jClone)
                jClone.combatHeartbeats = _newJsonObj(jClone.combatHeartbeats)
                local curMy = tonumber(jClone.combatSessions[myTag]) or 0
                if (curMy % 2) == 1 then
                    jClone.combatSessions[myTag] = curMy + 1
                end
                jClone.combatHeartbeats[myTag] = 0
                jClone.dirtyCombat = _anyOddCombatSession(jClone.combatSessions) and 1 or 0
                if CBRIRN.SaveJournal(jClone) then
                    st.persistedDirtyCombat = (tonumber(st.journal and st.journal.dirtyCombat) or 0) ~= 0 and 1 or 0
                    st.ownCombatDirty = false
                    j = st.journal
                end
            end
        end
    end

    -- Non-Ironman runs perform zero checkpoint/backup work and zero idle disk writes.
    if not isIronman or st.staleSessionFenced == true or not CBRIRN.IsStorageAvailable() then return end

    local ch = tonumber(chapter) or 0
    local ar = type(areaRes) == "string" and areaRes or ""
    if not inCombat and st.pendingCheckpoint == nil and not _isInRetryBackoff() then
        local committedCh = tonumber(j.lastChapter) or 0
        if st.lastChapter == nil then
            st.lastChapter = committedCh
        end
        local needsChapter = (ch > 0 and ch > committedCh)
        if not needsChapter and ch > 0 and ch == committedCh and st.checkedChapterDir ~= ch then
            local broot = CBRIRN.GetRunBackupRoot(profile.runId)
            if broot then
                local chPath = string.format("%s%schapter-%02d", broot, _sep(broot), ch)
                if not CBRIRN._dirExists(chPath) then
                    needsChapter = true
                else
                    st.checkedChapterDir = ch
                end
            end
        end
        local needsArea = (ar ~= "" and st.lastArea ~= nil and ar ~= st.lastArea)
        local needsInterval = (st.lastIntervalEpoch > 0 and (nowEpoch - st.lastIntervalEpoch) >= CBRIRN.INTERVAL_SECONDS)
        if st.lastArea == nil and ar ~= "" then
            st.lastArea = ar
        end
        if st.lastIntervalEpoch == 0 then
            st.lastIntervalEpoch = nowEpoch
        end
        if needsChapter or needsArea or needsInterval then
            local ok = CBRIRN.RequestCheckpoint(profile, needsChapter and "chapter" or (needsArea and "area" or "interval"), ch, ar)
            if not ok then
                _setRetryBackoff()
            end
        end
    end
end

function CBRIRN.IsIronmanLocked()
    if not CBRIRN.IsStorageAvailable() then return false end
    local st = CBRIRN._state
    if st.journalQuarantined == true or st.storageWritable == false or st.saveSlotUnreadable == true or st.staleSessionFenced == true then
        return false
    end
    local chm = _G.CBRCHM
    if type(chm) ~= "table" then return false end
    -- Read existing profile without calling GetRunProfile(), which would materialize
    -- a default Gold profile before a pending Silver/Custom New Game selection applies.
    local p = (type(chm._state) == "table") and chm._state.profile or nil
    if type(p) == "table" then
        return (tonumber(p.ironman) or 0) == 1
    end
    local runMod = _G.CBRRUN
    if type(runMod) == "table" and type(runMod.PeekPendingSelection) == "function" then
        local pending = runMod.PeekPendingSelection()
        if type(pending) == "table" then
            return (tonumber(pending.ironman) or 0) == 1
        end
    end
    return false
end

function CBRIRN.CanQuickLoad()
    if not CBRIRN.IsIronmanLocked() then return true end
    local chm = _G.CBRCHM
    if type(chm) == "table" and type(chm._isInCombat) == "function" and chm._isInCombat() then
        if type(chm._notify) == "function" then
            chm._notify("ironman_load", "Quick-load is paused during combat in Ironman mode.")
        end
        return false
    end
    return true
end

function CBRIRN.CanOpenSaveMenu()
    if not CBRIRN.IsIronmanLocked() then return true end
    local chm = _G.CBRCHM
    if type(chm) == "table" and type(chm._notify) == "function" then
        chm._notify("ironman_save", "Ironman uses one active autosave slot. Use Save & Quit or rest to checkpoint.")
    end
    return false
end

function CBRIRN.SaveCheckpointNow(reason)
    if not CBRIRN.IsIronmanLocked() then return false end
    local chm = _G.CBRCHM
    if type(chm) ~= "table" then return false end
    if type(chm._isInCombat) == "function" and chm._isInCombat() then
        if type(chm._notify) == "function" then
            chm._notify("ironman_save_combat", "Cannot save during combat in Ironman mode.")
        end
        return false
    end
    local p = chm.GetRunProfile()
    local ch = type(_G.EEex_GameState_GetGlobalInt) == "function"
        and (tonumber(_G.EEex_GameState_GetGlobalInt("CHAPTER")) or 0) or 0
    local ar = ""
    if type(chm._getPlayer1) == "function" then
        local okA, r = pcall(function()
            local p1 = chm._getPlayer1()
            return p1 and p1.m_pArea and p1.m_pArea.m_resref and p1.m_pArea.m_resref:get()
        end)
        if okA and type(r) == "string" then ar = r:upper() end
    end
    return CBRIRN.RequestCheckpoint(p, reason or "manual_quit", ch, ar)
end

local function _resolveMethodTarget(obj)
    local t = type(obj)
    if t == "table" then return obj end
    if t == "userdata" then
        local mt = getmetatable(obj)
        if type(mt) ~= "table" then return nil end
        local idx = rawget(mt, "__index")
        if type(idx) == "table" then return idx end
        return mt
    end
    return nil
end

CBRIRN._wrappedFuncs = CBRIRN._wrappedFuncs or setmetatable({}, { __mode = "k" })

local function _wrapScreenMethod(obj, methodName, origGlobalName, builder)
    local target = _resolveMethodTarget(obj)
    if not target then return false end
    local cur = target[methodName] or obj[methodName]
    if type(cur) ~= "function" then return false end
    if CBRIRN._wrappedFuncs[cur] then return true end
    -- Always refresh stored original when a screen method is replaced (R21).
    if origGlobalName then
        _G[origGlobalName] = cur
    end
    local wrapped = builder(cur)
    target[methodName] = wrapped
    CBRIRN._wrappedFuncs[wrapped] = true
    return true
end

function CBRIRN.InstallMenuGuards()
    CBRIRN._state.wrappedGuards = CBRIRN._state.wrappedGuards or {}
    local wg = CBRIRN._state.wrappedGuards
    if type(_G.Infinity_PushMenu) == "function" and not CBRIRN._wrappedFuncs[_G.Infinity_PushMenu] then
        _G._cbrirnOrigPushMenu = _G.Infinity_PushMenu
        local origPM = _G._cbrirnOrigPushMenu
        local wrappedPM = function(name, ...)
            if name == "SAVE" and not CBRIRN.CanOpenSaveMenu() then
                return
            end
            if name == "LOAD" and not CBRIRN.CanQuickLoad() then
                return
            end
            return origPM(name, ...)
        end
        _G.Infinity_PushMenu = wrappedPM
        CBRIRN._wrappedFuncs[wrappedPM] = true
    end
    wg["pushMenu"] = (type(_G.Infinity_PushMenu) == "function" and CBRIRN._wrappedFuncs[_G.Infinity_PushMenu] == true)
    if _wrapScreenMethod(_G.optionsScreen, "SaveGame", "_cbrirnOrigOptionsSaveGame", function(orig)
        return function(self, slot, ...)
            local st = CBRIRN._state
            if st._inInternalSave or not CBRIRN.IsIronmanLocked() then
                return orig(self, slot, ...)
            end
            CBRIRN.SaveCheckpointNow("options_save")
        end
    end) then wg["optionsScreen.SaveGame"] = true end
    if _wrapScreenMethod(_G.optionsScreen, "LoadGame", "_cbrirnOrigOptionsLoadGame", function(orig)
        return function(self, ...)
            if not CBRIRN.CanQuickLoad() then return end
            if type(_G.CBRRUN) == "table" and type(_G.CBRRUN.ClearPendingForLoad) == "function" then
                pcall(_G.CBRRUN.ClearPendingForLoad)
            end
            return orig(self, ...)
        end
    end) then wg["optionsScreen.LoadGame"] = true end
    if _wrapScreenMethod(_G.optionsScreen, "QuitGame", "_cbrirnOrigOptionsQuitGame", function(orig)
        return function(self, ...)
            local st = CBRIRN._state
            if st._inInternalQuit or not CBRIRN.IsIronmanLocked() then
                return orig(self, ...)
            end
            local function _callOrigQuit(...)
                local prevQ = st._inInternalQuit
                st._inInternalQuit = true
                local okQ, r1, r2, r3 = pcall(orig, self, ...)
                st._inInternalQuit = prevQ
                if not okQ then error(r1, 0) end
                return r1, r2, r3
            end
            local uc = st.unsavedQuitConfirm
            if type(uc) == "table" then
                if uc.armedUntil ~= nil and _nowEpoch() <= uc.armedUntil then
                    _clearDeferredQuit()
                    return _callOrigQuit(...)
                end
                _clearUnsavedQuitConfirm()
            end
            local chm = _G.CBRCHM
            local prof = (type(chm) == "table" and type(chm._state) == "table") and chm._state.profile or nil
            local beforeSeq = tonumber(prof and prof.activeSnapshotSeq) or 0
            if st.pendingCheckpoint == nil then
                local okReq = CBRIRN.SaveCheckpointNow("quit")
                local afterSeq = tonumber(prof and prof.activeSnapshotSeq) or 0
                if okReq and st.pendingCheckpoint == nil and afterSeq > beforeSeq then
                    _clearDeferredQuit()
                    return _callOrigQuit(...)
                end
                if not okReq and st.pendingCheckpoint == nil then
                    st.pendingQuit = {
                        fn = orig,
                        self = self,
                        args = { ... },
                        seq = nil,
                    }
                    _armQuitWithoutSave()
                    return
                end
            end
            if st.pendingCheckpoint ~= nil then
                st.pendingQuit = {
                    fn = orig,
                    self = self,
                    args = { ... },
                    seq = st.pendingCheckpoint.pendingSeq,
                }
                _clearUnsavedQuitConfirm()
                if type(prof) == "table" then
                    pcall(CBRIRN._pollPendingCheckpoint, prof, true)
                end
                if st.pendingCheckpoint ~= nil and type(st.pendingQuit) == "table" then
                    if type(chm) == "table" and type(chm._notify) == "function" then
                        pcall(chm._notify, "ironman_quit_wait", "Waiting for Ironman checkpoint before quitting...")
                    end
                end
                return
            end
        end
    end) then wg["optionsScreen.QuitGame"] = true end
    if _wrapScreenMethod(_G.worldScreen, "OnQuickSaveButtonClick", "_cbrirnOrigQuickSave", function(orig)
        return function(self, ...)
            local st = CBRIRN._state
            if st._inInternalQuickSave or not CBRIRN.IsIronmanLocked() then
                return orig(self, ...)
            end
            CBRIRN.SaveCheckpointNow("quicksave")
        end
    end) then wg["worldScreen.OnQuickSaveButtonClick"] = true end
    if _wrapScreenMethod(_G.worldScreen, "OnRestButtonClick", "_cbrirnOrigRestClick", function(orig)
        return function(self, ...)
            if CBRIRN.IsIronmanLocked() then
                CBRIRN.SaveCheckpointNow("rest")
            end
            return orig(self, ...)
        end
    end) then wg["worldScreen.OnRestButtonClick"] = true end
    if _wrapScreenMethod(_G.storeScreen, "OnRentRoomButtonClick", "_cbrirnOrigRentRoom", function(orig)
        return function(self, ...)
            local res = orig(self, ...)
            if CBRIRN.IsIronmanLocked() then
                CBRIRN.SaveCheckpointNow("inn_rest")
            end
            return res
        end
    end) then wg["storeScreen.OnRentRoomButtonClick"] = true end
    if _wrapScreenMethod(_G.saveScreen, "SaveGame", "_cbrirnOrigSaveScreenSave", function(orig)
        return function(self, slot, name, ...)
            local st = CBRIRN._state
            if st._inInternalSave or not CBRIRN.IsIronmanLocked() then
                return orig(self, slot, name, ...)
            end
            CBRIRN.SaveCheckpointNow("savescreen")
        end
    end) then wg["saveScreen.SaveGame"] = true end
    if _wrapScreenMethod(_G.loadScreen, "LoadGame", "_cbrirnOrigLoadScreenLoad", function(orig)
        return function(self, fileName, ...)
            if not CBRIRN.CanQuickLoad() then return end
            if type(_G.CBRRUN) == "table" and type(_G.CBRRUN.ClearPendingForLoad) == "function" then
                pcall(_G.CBRRUN.ClearPendingForLoad)
            end
            return orig(self, fileName, ...)
        end
    end) then wg["loadScreen.LoadGame"] = true end
    if _wrapScreenMethod(_G.startEngine, "OnContinueGame", "_cbrirnOrigStartContinue", function(orig)
        return function(self, ...)
            if type(_G.CBRRUN) == "table" and type(_G.CBRRUN.ClearPendingForLoad) == "function" then
                pcall(_G.CBRRUN.ClearPendingForLoad)
            end
            return orig(self, ...)
        end
    end) then wg["startEngine.OnContinueGame"] = true end
    CBRIRN._state.saveGuardWrapped = (wg["optionsScreen.SaveGame"] == true and wg["saveScreen.SaveGame"] == true)
end

local EXPECTED_MENU_GUARDS = {
    "pushMenu",
    "optionsScreen.SaveGame",
    "optionsScreen.LoadGame",
    "optionsScreen.QuitGame",
    "worldScreen.OnQuickSaveButtonClick",
    "worldScreen.OnRestButtonClick",
    "storeScreen.OnRentRoomButtonClick",
    "saveScreen.SaveGame",
    "loadScreen.LoadGame",
    "startEngine.OnContinueGame",
}

local function _liveMethodIsWrapped(obj, methodName)
    local target = _resolveMethodTarget(obj)
    if not target then return false end
    local cur = target[methodName] or obj[methodName]
    return type(cur) == "function" and CBRIRN._wrappedFuncs[cur] == true
end

function CBRIRN.AreAllMenuGuardsInstalled()
    if type(_G.Infinity_PushMenu) ~= "function" or CBRIRN._wrappedFuncs[_G.Infinity_PushMenu] ~= true then
        return false
    end
    return _liveMethodIsWrapped(_G.optionsScreen, "SaveGame")
        and _liveMethodIsWrapped(_G.optionsScreen, "LoadGame")
        and _liveMethodIsWrapped(_G.optionsScreen, "QuitGame")
        and _liveMethodIsWrapped(_G.worldScreen, "OnQuickSaveButtonClick")
        and _liveMethodIsWrapped(_G.worldScreen, "OnRestButtonClick")
        and _liveMethodIsWrapped(_G.storeScreen, "OnRentRoomButtonClick")
        and _liveMethodIsWrapped(_G.saveScreen, "SaveGame")
        and _liveMethodIsWrapped(_G.loadScreen, "LoadGame")
        and _liveMethodIsWrapped(_G.startEngine, "OnContinueGame")
end

return CBRIRN
