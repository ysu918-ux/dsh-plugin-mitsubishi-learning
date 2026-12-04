# 官方 Open Interface 方法目录（302 个业务方法）

本页是 `GXW3Call.dll` 类型库的**完整方法清单**，含 vtable 索引与参数方向。

**来源**：`py-gxw3call` 仓库 `src/gxw3call/data/GXW3Call_tlb.txt`（108 KB TypeLib 文本导出），
用该仓库 `typelib.py` 的解析规则在本机重算（纯文本解析，64 位 Python 即可，不加载 DLL）。
本包**没有**自己解析 MSFT 二进制，此页属**二手整理**，不是厂商文档。

## 目录

- [一、口径：302 与 321 都对，只是数法不同](#一口径302-与-321-都对只是数法不同)
- [工程（Project） — `IGXW3CallProject`](#工程project--igxw3callproject)
- [通信（Communication） — `IGXW3CallCommunication`](#通信communication--igxw3callcommunication)
- [产品/枚举（Product） — `IGXW3CallProduct`](#产品枚举product--igxw3callproduct)
- [会话（Session） — `IGXW3CallSession`](#会话session--igxw3callsession)
- [视图（View） — `IGXW3CallView`](#视图view--igxw3callview)
- [传送（Transmitter） — `IGXW3CallTransmitter`](#传送transmitter--igxw3calltransmitter)
- [三、关键结构体](#三关键结构体)
- [四、全部 120 个结构体索引](#四全部-120-个结构体索引)
- [五、使用纪律](#五使用纪律)

## 一、口径：302 与 321 都对，只是数法不同

| 口径 | 数字 | 含义 |
|---|---:|---|
| 类型库业务方法 | **302** | 六个业务接口去掉 `IUnknown`/`IDispatch` 那 7 个槽之后的 `FUNC` 总数 |
| 32 位宿主 `Get-Member` | **321** | 在 6 个 coclass 实例上看到的方法数，含属性访问器等额外 19 个 |

分接口对比：

| 接口 | 类型库业务方法 | `Get-Member` | 差 |
|---|---:|---:|---:|
| `IGXW3CallProject` | 89 | 104 | +15 |
| `IGXW3CallCommunication` | 163 | 164 | +1 |
| `IGXW3CallProduct` | 14 | 14 | +0 |
| `IGXW3CallSession` | 9 | 9 | +0 |
| `IGXW3CallView` | 26 | 29 | +3 |
| `IGXW3CallTransmitter` | 1 | 1 | +0 |
| **合计** | **302** | **321** | **+19** |

**引用纪律**：说「302」时必须说明是类型库口径；说「321」时必须带「GX Works3 1.130L + 32 位宿主 `Get-Member`」。两个数字不能混用，也不能互相否证。

`IComponentRegistrar`（6 个）与 `IGXW3CallTransmitterEvent`（1 个）不属于六个业务 coclass，未计入 302。

## 工程（Project） — `IGXW3CallProject`

coclass `GXW3CallProject` ｜ IID `e08d3c60-12e5-4f3c-9a79-315cfbfe3389` ｜ CLSID `b8fb0f14-3102-4c45-bc50-ddd931402475` ｜ **89 个业务方法**（vtable 从 7 起）

| vtbl | 方法 | 参数 |
|---:|---|---|
| 7 | `Initialize` | in `IUnknown*` lpCommandSender |
| 8 | `GetPlcTypeString` | in `byte[32]` lpbCallID, out `BSTR*` lpszPlcTypeString, out `long*` lplReturnCode |
| 9 | `CreateNewProject` | in `BSTR` bstrProjectPath, in `BSTR` bstrTitle, in `long` lSaveType, in `ulong` dwPlcSeries, in `ulong` dwPlcType, in `ulong` dwLanguageType, in `ushort` wTimeOut, in `long` lUserInterfaceMode, out `byte[32]` lpbCallID, out `long*` lplReturnCode |
| 10 | `OpenProject` | in `BSTR` bstrProjectPath, in `ushort` wTimeOut, in `long` lUserInterfaceMode, out `byte[32]` lpbCallID, inout `long*` pbIsReadOnly, out `long*` lplReturnCode |
| 11 | `CloseProject` | in `byte[32]` lpbCallID, in `long` lOption, out `long*` lplReturnCode |
| 12 | `AttachProject` | in `BSTR` bstrProjectPath, out `byte[32]` lpbCallID, out `long*` pbIsReadOnly, out `long*` lplReturnCode |
| 13 | `SaveProject` | in `byte[32]` lpbCallID, out `long*` lplReturnCode |
| 14 | `SaveAsProject` | in `byte[32]` lpbCallID, in `BSTR` bstrNewProjectPath, in `BSTR` bstrNewTitle, in `long` lSaveType, in `long` lInheritanceRights, out `long*` lplReturnCode |
| 15 | `DeleteProject` | in `byte[32]` lpbCallID, in `BSTR` bstrProjectPath, in `long` bDeleteWorkspaceIfEmpty, in `ushort` wTimeOut, out `long*` lplReturnCode |
| 16 | `RenameProject` | in `BSTR` bstrProjectPath, in `BSTR` bstrNewProjectName, in `ushort` wTimeOut, out `long*` lplReturnCode |
| 17 | `IsProjectOpened` | in `BSTR` bstrProjectPath, out `long*` lplOpenCount, out `long*` lplReturnCode |
| 18 | `GetProjectStatus` | in `byte[32]` lpbCallID, in `BSTR` bstrProjectPath, in `ushort` wTimeOut, out `ulong*` lpdwStatus, out `long*` lplReturnCode |
| 19 | `SetProjectStatus` | in `byte[32]` lpbCallID, in `ulong` dwStatus, out `long*` lplReturnCode |
| 20 | `GetPlcType` | in `byte[32]` lpbCallID, in `ulong*` lpdwPlcType, in `ulong*` lpdwPlcSeries, out `long*` lplReturnCode |
| 21 | `GetDefaultConnection` | in `byte[32]` lpbCallID, out `_ST_CONNECTION_INFO*` lpstConnectionInfo, out `BSTR*` lpbstrConnectionName, out `long*` lplReturnCode |
| 22 | `SetDefaultConnection` | in `byte[32]` lpbCallID, in `_ST_CONNECTION_INFO` stConnectionInfo, out `long*` lplReturnCode |
| 23 | `InitializeEX` | in `IUnknown*` lpCommandSender, in `BSTR` bstrCultureName |
| 24 | `ExportProjectXml` | in `byte[32]` lpbCallID, in `BSTR` bstrExportFilePath, in `long` bFormat, out `long*` lplExportErrors, out `long*` lplReturnCode |
| 25 | `ExportObjectXml` | in `byte[32]` lpbCallID, in `BSTR` bstrExportFilePath, in `long` bFormat, in `BSTR` bstrObjectName, in `long` lObjectType, out `long*` lplExportErrors, out `long*` lplReturnCode |
| 26 | `ImportProjectXml` | in `byte[32]` lpbCallID, in `BSTR` bstrImportFilePath, in `long` lImportFlags, in `long` lImportMode, in `BSTR` bstrReservedForFutureUse, out `long*` lplImportErrors, out `long*` lplReturnCode |
| 27 | `DeleteProjectViewObject` | in `byte[32]` lpbCallID, in `BSTR` bstrObjectName, in `long` lObjectType, out `long*` lplReturnCode |
| 28 | `CalcDataCRC` | in `byte[32]` lpbCallID, in `void*` lpvData, in `long` lDataSize, in `long` bFileFooter, in `long` lCRCType, in `long` bMirror, out `uint64*` lpullCRC, out `long*` lplReturnCode |
| 29 | `ExportProjectXmlExt` | in `byte[32]` lpbCallID, in `BSTR` bstrExportFilePath, in `long` bFormat, in `long` lExportMode, out `long*` lplExportErrors, out `long*` lplReturnCode |
| 30 | `ExportObjectXmlExt` | in `byte[32]` lpbCallID, in `BSTR` bstrExportFilePath, in `long` bFormat, in `BSTR` bstrObjectName, in `long` lObjectType, in `long` lExportMode, out `long*` lplExportErrors, out `long*` lplReturnCode |
| 31 | `CreateNewProjectWithPassword` | in `BSTR` bstrProjectPath, in `BSTR` bstrTitle, in `long` lSaveType, in `ulong` dwPlcSeries, in `ulong` dwPlcType, in `ulong` dwLanguageType, in `ushort` wTimeOut, in `long` lUserInterfaceMode, in `BSTR` bstrUserName, in `BSTR` bstrPassword, out `byte[32]` lpbCallID, out `long*` lplReturnCode |
| 32 | `OpenProjectWithPassword` | in `BSTR` bstrProjectPath, in `ushort` wTimeOut, in `long` lUserInterfaceMode, in `BSTR` bstrUserName, in `BSTR` bstrPassword, out `byte[32]` lpbCallID, inout `long*` pbIsReadOnly, out `long*` lplReturnCode |
| 33 | `ChangePlcType` | in `byte[32]` lpbCallID, in `ulong` dwPlcSeries, in `ulong` dwPlcType, in `BSTR` bstrUserName, in `BSTR` bstrPassword, in `BSTR` bstrNewProjectPath, in `long` bOverwrite, out `long*` lplReturnCode |
| 34 | `GetEZSocketOpenParam` | in `byte[32]` lpbCallID, out `_ST_ECMOPEN_W*` lpstComOpen, out `long*` lplReturnCode |
| 35 | `SaveFileStartupData` | in `byte[32]` lpbCallID, in `BSTR` bstrProjectPath, in `ushort` wSaveFlag, out `long*` lplReturnCode |
| 36 | `LoadFileStartupData` | in `byte[32]` lpbCallID, in `BSTR` bstrProjectPath, in `ushort` wLoadFlag, out `long*` lplReturnCode |
| 37 | `IsProjectModified` | in `byte[32]` lpbCallID, out `long*` lpbIsModified, out `long*` lplReturnCode |
| 38 | `IsProjectCompiled` | in `byte[32]` lpbCallID, out `long*` lpbIsCompiled, out `long*` lplReturnCode |
| 39 | `RenameObject` | in `byte[32]` lpbCallID, in `BSTR` bstrObjectName, in `long` lObjectType, in `BSTR` bstrNewObjectName, out `long*` lplReturnCode |
| 40 | `BuildProject` | in `byte[32]` lpbCallID, out `ulong*` lpdwError, out `ulong*` lpdwWarning, out `ulong*` lpdwCheckWarning, out `long*` lplReturnCode |
| 41 | `RebuildProject` | in `byte[32]` lpbCallID, in `long` lLabelAssignmentType, in `long` bCheckProgram, out `ulong*` lpdwError, out `ulong*` lpdwWarning, out `ulong*` lpdwCheckWarning, out `long*` lplReturnCode |
| 42 | `GetSystemHardwareConfiguration` | in `byte[32]` lpbCallID, out `_stSystemConfigInfo*` lpSystem, out `long*` lplReturnCode |
| 43 | `CreateNewProjectWithPasswordExt` | in `BSTR` bstrProjectPath, in `BSTR` bstrTitle, in `long` lSaveType, in `ulong` dwPlcSeries, in `ulong` dwPlcType, in `ulong` dwLanguageType, in `ushort` wTimeOut, in `long` lUserInterfaceMode, in `BSTR` bstrUserName, in `BSTR` bstrPassword, in `ulong` dwOperationMode, out `byte[32]` lpbCallID, out `long*` lplReturnCode |
| 44 | `GetOperationMode` | in `byte[32]` lpbCallID, in `BSTR` bstrProjectPath, in `ushort` wTimeOut, out `ulong*` lpdwOperationMode, out `long*` lplReturnCode |
| 45 | `GetConnectionList` | in `byte[32]` lpbCallID, out `ulong*` lpdwSize, out `_ST_CONNECTION_INFO_ALL**` lpstConnectionList, out `long*` lplReturnCode |
| 46 | `CreateNewProjectForChangePcType` | in `ulong` dwPlcSeries, in `ulong` dwPlcType, in `ushort` wTimeOut, in `long` lUserInterfaceMode, out `byte[32]` lpbCallID, out `long*` lplReturnCode |
| 47 | `PastePrivateData` | in `byte[32]` lpbCallID, in `ulong` dwSize, in `byte*` lpucData, in `BSTR` bstrProgDataMapFileName, out `long*` lplReturnCode |
| 48 | `ImportPrivateData` | in `byte[32]` lpbCallID, in `ulong` dwSize, in `byte*` lpucData, in `BSTR` bstrProgDataMapFileName, out `long*` lplReturnCode |
| 49 | `GetTempraryFolder` | in `byte[32]` lpbCallID, out `BSTR*` lpszTemporaryFolder, out `long*` lplReturnCode |
| 50 | `ChangeDeviceForChangePcType` | in `byte[32]` lpbCallID, in `ulong` dwConvPattern, in `BSTR` bstrProgDataMapFileName, out `long*` lplReturnCode |
| 51 | `CloseProjectForChangePcType` | in `byte[32]` lpbCallID, in `long` lOption, out `long*` lplReturnCode |
| 52 | `ChangePlcTypeExt` | in `byte[32]` lpbCallID, in `ulong` dwPlcSeries, in `ulong` dwPlcType, in `ulong` dwOperationMode, in `BSTR` bstrUserName, in `BSTR` bstrPassword, in `BSTR` bstrNewProjectPath, in `long` bOverwrite, out `long*` lplReturnCode |
| 53 | `GetSystemHardwareConfigurationFXV` | in `byte[32]` lpbCallID, out `_stSystemConfigInfoFXV*` lpSystem, out `long*` lplReturnCode |
| 54 | `ImportPlcFormatData` | in `byte[32]` lpbCallID, in `ulong` dwPlcFileDataSize, in `_ST_PLC_FILE_DATA*` lpstPlcFileDataList, in `BSTR` bstrTargetFolder, out `long*` lplReturnCode |
| 55 | `ExportPlcFormatData` | in `byte[32]` lpbCallID, in `ulong` dwPlcFileDataSize, in `_ST_PLC_FILE_DATA*` lpstPlcFileDataList, in `BSTR` bstrTargetFolder, out `long*` lplReturnCode |
| 56 | `ExportProgramViewHtml` | in `byte[32]` lpbCallID, in `BSTR` bstrProgramName, in `BSTR` bstrExportFilePath, out `long*` lplReturnCode |
| 57 | `GetEZSocketOpenParamExt` | in `byte[32]` lpbCallID, in `BSTR` bstrProjectPath, in `ushort` wTimeOut, out `_ST_ECMOPEN_W*` lpstComOpen, out `long*` lplReturnCode |
| 58 | `GetGlobalLabelListNames` | in `byte[32]` lpbCallID, out `ulong*` lpdwSize, out `_ST_OBJNAME**` lppstNames, out `long*` lplReturnCode |
| 59 | `GetSDTNames` | in `byte[32]` lpbCallID, out `ulong*` lpdwSize, out `_ST_OBJNAME**` lppstNames, out `long*` lplReturnCode |
| 60 | `GetPOUNames` | in `byte[32]` lpbCallID, in `long` lPOUType, out `ulong*` lpdwSize, out `_ST_OBJNAME**` lppstNames, out `long*` lplReturnCode |
| 61 | `GetLabels` | in `byte[32]` lpbCallID, in `long` lLabelListType, in `BSTR` bstrLabelListName, in `long` lClassFilter, in `long` lRequestedProperties, out `ulong*` lpdwSize, out `_ST_LABEL_INFO***` lpppstLabels, out `long*` lplReturnCode |
| 62 | `ExportLibrary` | in `byte[32]` lpbCallID, in `BSTR` bstrFilePath, in `long` bAllowOverwrite, out `long*` lplReturnCode |
| 63 | `OpenLibrary` | in `BSTR` bstrFilePath, in `ushort` wTimeOut, in `long` lUserInterfaceMode, in `BSTR` bstrPassword, out `byte[32]` lpbCallID, out `long*` lplReturnCode |
| 64 | `GetLabelAssignment` | in `byte[32]` lpbCallID, in `BSTR` bstrLabelName, in `BSTR` bstrObjectName, in `long` lObjecType, out `BSTR*` lpbstrLabelAssignment, out `BSTR*` lpbstrLabelClass, out `BSTR*` lpbstrLabelDataType, out `long*` lplReturnCode |
| 65 | `UpdateLibraryPou` | in `byte[32]` lpbCallID, in `BSTR` bstrLibraryPath, in `ulong` dwObjectCount, in `_ST_PROJECT_OBJECT*` lpstObjectList, in `long` bUpdateDependentObjects, out `long*` lplErrorCount, out `_ST_UPDATELIBPOU_ERROR**` lppstErrorDetail, out `long*` lplReturnCode |
| 66 | `GetMemCardFilePasswordTargetList` | in `byte[32]` lpbCallID, in `long` lDriveNo, in `BSTR` bstrTargetFolder, out `ulong*` lpdwFilePasswordSize, out `_ST_FILE_PASSWORD**` lpstFilePasswordList, out `long*` lplReturnCode |
| 67 | `SimpleVerifyProject` | in `byte[32]` lpbCallID, in `BSTR` bstrProjectPath, in `BSTR` bstrReportFilePath, in `BSTR` bstrSourceHeader, in `BSTR` bstrDestinationHeader, out `long*` lpbIsIdentical, out `long*` lplReturnCode |
| 68 | `SetConnectionList` | in `byte[32]` lpbCallID, in `BSTR` bstrDefaultConnectionName, in `ulong` dwSize, in `_ST_CONNECTION_INFO_ALL*` lpstConnectionList, out `long*` lplReturnCode |
| 69 | `OpenGxw2ProjectForARConvert` | in `BSTR` bstrProjectPath, in `ushort` wTimeOut, out `byte[32]` lpbCallID, out `long*` lplReturnCode |
| 70 | `GetUpdateTimeList` | in `byte[32]` lpbCallID, in `BSTR` bstrProjectPath, in `ushort` wTimeOut, out `ulong*` lpdwUpdateSize, out `_ST_UPDATE_TIME_DATA**` lpstUpdateList, out `long*` lplReturnCode |
| 71 | `GetProgramNo` | in `byte[32]` lpbCallID, in `BSTR` bstrProgramName, out `ushort*` lpwProgramNo, out `long*` lplReturnCode |
| 72 | `ExportPlcFormatDataExt` | in `byte[32]` lpbCallID, in `ulong` dwPlcFileDataSize, in `_ST_PLC_FILE_DATA*` lpstPlcFileDataList, in `BSTR` bstrTargetFolder, out `long*` lplReturnCode |
| 73 | `GetPOUsLockedByBlockPassword` | in `byte[32]` lpbCallID, in `long` lPOUType, out `ulong*` lpdwSize, out `_ST_OBJNAME**` lppstNames, out `long*` lplReturnCode |
| 74 | `UnlockPOUBlockPassword` | in `byte[32]` lpbCallID, in `BSTR` bstrPOUName, in `BSTR` bstrPassword, out `long*` lplReturnCode |
| 75 | `AddPOUBlockPassword` | in `byte[32]` lpbCallID, in `BSTR` bstrPOUName, in `BSTR` bstrPassword, in `long` lOptions, out `long*` lplReturnCode |
| 76 | `GetFileListForDownload` | in `byte[32]` lpbCallID, out `ulong*` lpdwFileListSize, out `_ST_PLC_FILE_DATA**` lpstFileList, out `long*` lplReturnCode |
| 77 | `GetExecutingFunctions` | in `byte[32]` lpbCallID, out `ulong*` ldwExecutingFunctions, out `long*` lplReturnCode |
| 78 | `BuildProjectExt` | in `byte[32]` lpbCallID, out `ulong*` lpdwError, out `ulong*` lpdwWarning, out `ulong*` lpdwCheckWarning, out `long*` lplReturnCode |
| 79 | `RebuildProjectExt` | in `byte[32]` lpbCallID, in `long` lLabelAssignmentType, in `long` bCheckProgram, out `ulong*` lpdwError, out `ulong*` lpdwWarning, out `ulong*` lpdwCheckWarning, out `long*` lplReturnCode |
| 80 | `OpenProjectWithPasswordExt` | in `BSTR` bstrProjectPath, in `ushort` wTimeOut, in `long` lUserInterfaceMode, in `BSTR` bstrUserName, in `BSTR` bstrPassword, in `BSTR` bstrProjectPassword, out `byte[32]` lpbCallID, inout `long*` pbIsReadOnly, out `long*` lplReturnCode |
| 81 | `RenameProjectExt` | in `BSTR` bstrProjectPath, in `BSTR` bstrNewProjectName, in `ushort` wTimeOut, in `BSTR` bstrUserName, in `BSTR` bstrPassword, in `BSTR` bstrProjectPassword, out `long*` lplReturnCode |
| 82 | `SimpleVerifyProjectExt` | in `byte[32]` lpbCallID, in `BSTR` bstrProjectPath, in `BSTR` bstrReportFilePath, in `BSTR` bstrSourceHeader, in `BSTR` bstrDestinationHeader, in `BSTR` bstrUserName, in `BSTR` bstrPassword, in `BSTR` bstrProjectPassword, out `long*` lpbIsIdentical, out `long*` lplReturnCode |
| 83 | `ImportPlcFormatDataExt` | in `byte[32]` lpbCallID, in `ulong` dwPlcFileDataSize, in `_ST_PLC_FILE_DATA*` lpstPlcFileDataList, in `BSTR` bstrTargetFolder, in `BSTR` bstrProjectPassword, out `long*` lplReturnCode |
| 84 | `CreateNewProjectFromRecordingFile` | in `BSTR` bstrRecordingFilePath, in `ushort` wTimeOut, in `long` lUserInterfaceMode, out `byte[32]` lpbCallID, out `long*` lplReturnCode |
| 85 | `GetLabelAssignmentExt` | in `byte[32]` lpbCallID, in `BSTR` bstrLabelName, in `BSTR` bstrObjectName, in `long` lObjectType, in `ulong` dwGetLabelListMaxSize, out `ulong*` lpdwLabelDataCount, out `ulong*` lpdwLabelDataListSize, out `_ST_LABEL_ASSIGNMENT_DATA**` lpstLabelDataList, out `long*` lplReturnCode |
| 86 | `GetLabelDeviceComment` | in `byte[32]` lpbCallID, in `BSTR` bstrName, in `BSTR` bstrObjectName, in `long` lObjectType, in `long` lRequestedProperties, out `BSTR*` lpbstrComment, out `long*` lplReturnCode |
| 87 | `CreateNewProjectForTypeModel` | in `BSTR` bstrProjectPath, in `BSTR` bstrTitle, in `long` lSaveType, in `ulong` dwPlcSeries, in `ulong` dwPlcTypeModel, in `ulong` dwPlcAxisNum, in `ulong` dwNetworkType, in `ulong` dwLanguageType, in `ushort` wTimeOut, in `long` lOpenInterfaceMode, in `BSTR` bstrUserName, in `BSTR` bstrPassword, in `ulong` dwMode, out `byte[32]` lpbCallID, out `long*` lplReturnCode |
| 88 | `ExportParameterXml` | in `byte[32]` lpbCallID, in `BSTR` bstrExportFilePath, in `long` lUnitType, out `long*` lplReturnCode |
| 89 | `GetSimulatorNo` | in `byte[32]` lpbCallID, out `ushort*` lpwSystemID, out `ushort*` lpwCPUID, out `ushort*` lpwSimulatorType, out `long*` lplReturnCode |
| 90 | `GetProjectStatusExt` | in `byte[32]` lpbCallID, in `BSTR` bstrProjectPath, in `ushort` wTimeOut, in `BSTR` bstrProjectPassword, out `ulong*` lpdwStatus, out `long*` lplReturnCode |
| 91 | `GetOperationModeExt` | in `byte[32]` lpbCallID, in `BSTR` bstrProjectPath, in `ushort` wTimeOut, in `BSTR` bstrProjectPassword, out `ulong*` lpdwOperationMode, out `long*` lplReturnCode |
| 92 | `GetProjectSecurityVersion` | in `byte[32]` lpbCallID, in `BSTR` bstrProjectPath, in `ushort` wTimeOut, out `ulong*` lpdwSecurityVersion, out `long*` lplReturnCode |
| 93 | `GetEZSocketOpenParamExt2` | in `byte[32]` lpbCallID, in `BSTR` bstrProjectPath, in `ushort` wTimeOut, in `BSTR` bstrProjectPassword, out `_ST_ECMOPEN_W*` lpstComOpen, out `long*` lplReturnCode |
| 94 | `GetLabelCategory` | in `byte[32]` lpbCallID, in `BSTR` bstrLabelName, in `BSTR` bstrObjectName, in `long` lObjectType, out `ulong*` lpdwLabelCategory, out `long*` lplReturnCode |
| 95 | `ExportUsedDeviceAndLabel` | in `byte[32]` lpbCallID, in `BSTR` bstrExportFilePath, out `long*` lplReturnCode |

## 通信（Communication） — `IGXW3CallCommunication`

coclass `GXW3CallCommunication` ｜ IID `69f228f8-5ec3-4dc6-b870-63dc1a258aee` ｜ CLSID `59f35404-36d9-4291-92de-1e8f5f540f13` ｜ **163 个业务方法**（vtable 从 7 起）

| vtbl | 方法 | 参数 |
|---:|---|---|
| 7 | `Initialize` | in `IUnknown*` lpCommandSender |
| 8 | `NeoWhoAreYou` | in `byte[32]` lpbCallID, in `long` lEntryFlag, in `long` lSelectFlag, in `long` lRmtPassFlag, out `ulong*` lpwCncttype, out `BSTR*` lpbstrCpuStr, out `long*` lplCpuCnt, out `long*` lplCpuNo, out `ushort*` lpwCpuSystem, out `ulong*` lplExtCpuCode, out `long*` lplReturnCode |
| 9 | `SetPlcStatusMode` | in `byte[32]` lpbCallID, in `long` lPlcStatus, out `long*` lplReturnCode |
| 10 | `GetPlcRunStatus` | in `byte[32]` lpbCallID, out `ushort*` lpwPlcStatusResult, out `long*` lplReturnCode |
| 11 | `GetStationType` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wNetworkType, out `ushort*` lpwStationType, out `long*` lplReturnCode |
| 12 | `ReadUnitParameter` | in `byte[32]` lpbCallID, out `byte[32]` lpbCreateCallID, out `long*` lplReturnCode |
| 13 | `ReleaseReadData` | in `byte[32]` lpbCallID, out `long*` lplReturnCode |
| 14 | `GetCCLinkIEFieldRefreshParam` | in `byte[32]` lpbCallID, in `ushort` wIONumber, out `ulong*` lpdwRefreshDeviceParamSize, out `_ST_GXW3_TENSO_REF_CCIE_FIELD**` lpstRefreshDeviceParamAry, out `long*` lplReturnCode |
| 15 | `GetCCLinkIEFieldRefreshDeviceSetting` | in `byte[32]` lpbCallID, in `ushort` wIONumber, out `ulong*` lpdwRefreshDeviceSettingSize, out `_ST_GXW3_NETREF_CCIE_FIELD_CONFIG**` lpstRefreshDeviceSettingAry, out `long*` lplReturnCode |
| 16 | `OpenOnline` | in `byte[32]` lpbCallID, in `ulong` dwOnlineOperation, out `long*` lplReturnCode |
| 17 | `CloseOnline` | in `byte[32]` lpbCallID, in `ulong` dwOnlineOperation, out `long*` lplReturnCode |
| 18 | `CheckSLMPCommandUse` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wStationNumber, out `long*` lpbIsPossibleToUseSLMP, out `long*` lplReturnCode |
| 19 | `ReadCCLinkIEFieldInfo` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wStationNumber, in `ulong` dwInfoType, out `ulong*` lpdwUnitInfoSize, out `ulong**` lpdwUnitInfoArray, out `long*` lplReturnCode |
| 20 | `ExecuteSLMPCommand` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wStationNumber, in `ushort` wCommand, in `ushort` wSubCommand, in `ulong` dwReqDataSize, in `byte*` lpbyReqData, in `ulong` dwResDataSize, out `ulong*` lpdwReceiveResDataSize, out `byte**` lpbyResData, out `ushort*` lpwPDURetCode, out `long*` lplReturnCode |
| 21 | `ReadCCLinkIEFieldRefreshDevice` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wStationNumber, in `ulong` dwRefreshDeviceType, in `ulong` dwRefreshDeviceAddress, in `ulong` dwDataSize, out `ushort*` lpwData, out `long*` lplReturnCode |
| 22 | `WriteCCLinkIEFieldRefreshDevice` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wStationNumber, in `ulong` dwRefreshDeviceType, in `ulong` dwRefreshDeviceAddress, in `ulong` dwDataSize, in `ushort*` lpwData, out `long*` lplReturnCode |
| 23 | `ReadDeviceRandom` | in `byte[32]` lpbCallID, in `BSTR*` lpbstrAddress, in `ulong` dwDataSize, out `ushort*` lpwData, out `long*` lplReturnCode |
| 24 | `GetCCLinkIEFieldConfig` | in `byte[32]` lpbCallID, in `ushort` wIONumber, out `ulong*` lpdwConfigDataArraySize, out `byte**` lpbyConfigDataArray, out `long*` lplReturnCode |
| 25 | `ReadCCIEFieldSlaveUnitInfo` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wStationNumber, out `ulong*` lpdwSlaveUnitInfoSize, out `_ST_GX3_CCIE_FIELD_SLAVE_UNIT_INFO_WRAP**` lpstSlaveUnitInfoArray, out `long*` lplReturnCode |
| 26 | `GetCCLinkRefreshDevice` | in `byte[32]` lpbCallID, in `ushort` wIONumber, out `ulong*` lpdwDeviceInfoSize, out `_ST_DEVICE_NAME**` lpstDeviceInfoArray, out `long*` lplReturnCode |
| 27 | `ReadCCLinkInfo` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wStationNumber, in `ulong` dwInfoType, out `ulong*` lpdwDataSize, out `ulong**` lpdwUnitInfoArray, out `long*` lplReturnCode |
| 28 | `CCLinkMessageTransmitOpen` | in `byte[32]` lpbCallID, out `long*` lplReturnCode |
| 29 | `CCLinkMessageTransmitExecuteRequest` | in `byte[32]` lpbCallID, in `long` lIONumber, in `long` lStationNumber, in `long` lVersion, in `ulong` dwSendDataSize, in `char*` lpcSendData, out `long*` lplReturnCode |
| 30 | `CCLinkMessageTransmitResultRead` | in `byte[32]` lpbCallID, in `long` lIONumber, in `long` lStationNumber, in `long` lVersion, out `long*` lplStatoinRSTS, out `ulong*` lpdwSendProressSize, out `ulong*` lpdwSendDataSize, out `ulong*` lpdwReceiveProressSize, out `ulong*` lpdwReceiveDataSize, out `char**` lpcReceiveData, out `long*` lplReturnCode |
| 31 | `CCLinkMessageTransmitClose` | in `byte[32]` lpbCallID, out `long*` lplReturnCode |
| 32 | `ReadCCLinkRefreshDevice` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wStationNumber, in `ulong` dwRefreshDeviceType, in `ulong` dwRefreshDeviceAddress, in `ulong` dwDataSize, out `ushort*` lpwData, out `long*` lplReturnCode |
| 33 | `WriteCCLinkRefreshDevice` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wStationNumber, in `ulong` dwRefreshDeviceType, in `ulong` dwRefreshDeviceAddress, in `ulong` dwDataSize, in `ushort*` lpwData, out `long*` lplReturnCode |
| 34 | `GetCCLinkMode` | in `byte[32]` lpbCallID, in `ushort` wIONumber, out `ushort*` lpwMode, out `long*` lplReturnCode |
| 35 | `GetCCLinkConfig` | in `byte[32]` lpbCallID, in `ushort` wIONumber, out `ulong*` lpdwConfigDataArraySize, out `byte**` lpbyConfigDataArray, out `long*` lplReturnCode |
| 36 | `GetCCLinkRefreshParam` | in `byte[32]` lpbCallID, in `ushort` wIONumber, out `ulong*` lpdwRefreshDeviceParamSize, out `_ST_GXW3_TENSO_REF_CCLINK**` lpstRefreshDeviceParamAry, out `long*` lplReturnCode |
| 37 | `GetCCLinkRefreshDeviceSetting` | in `byte[32]` lpbCallID, in `ushort` wIONumber, out `ulong*` lpdwRefreshDeviceSettingSize, out `_ST_GXW3_NETREF_CCLINK_CONFIG**` lpstRefreshDeviceSettingAry, out `long*` lplReturnCode |
| 38 | `GetPlcFileList` | in `byte[32]` lpbCallID, in `long` lDriveNo, out `ulong*` lpdwPlcFileSize, out `_ST_PLC_FILE**` lpstPlcFileList, out `long*` lplReturnCode |
| 39 | `GetFilePasswordTargetList` | in `byte[32]` lpbCallID, in `long` lDriveNo, out `ulong*` lpdwFilePasswordSize, out `_ST_FILE_PASSWORD**` lpstFilePasswordList, out `long*` lplReturnCode |
| 40 | `SetRemotePassword` | in `byte[32]` lpbCallID, in `BSTR` bstrRemotePassword, out `long*` lplReturnCode |
| 41 | `Upload` | in `byte[32]` lpbCallID, in `ulong` dwPlcFileDataSize, in `_ST_PLC_FILE_DATA*` lpstPlcFileDataList, out `long*` lplReturnCode |
| 42 | `GetCCIEFMountData` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wNetworkNumber, in `ushort` wStationNumber, out `_STCCIEF_MOUNT_INFO*` lpstCCIEFMountInfo, out `_STCCIEF_UNIT_INFO*` lpstCCIEFUnitInfo, out `ulong*` lpdwEXError, out `long*` lplReturnCode |
| 43 | `GetCCIECMountData` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wNetworkNumber, out `_STCCIEC_MOUNT_INFO*` lpstCCIECMountInfo, out `_STCCIEC_UNIT_INFO*` lpstCCIECUnitInfo, out `ulong*` lpdwEXError, out `long*` lplReturnCode |
| 44 | `GetIQRSeriesMountData` | in `byte[32]` lpbCallID, in `long` bIsCommonCheck, out `_ST_IQR_MOUNT_INFO*` lpstIQRMountInfo, out `ulong*` lpdwEXError, out `long*` lplReturnCode |
| 45 | `InitializeEX` | in `IUnknown*` lpCommandSender, in `BSTR` bstrCultureName |
| 46 | `RequestAutoDetectEtherNode` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wNetworkNumber, in `ushort` wStationNumber, out `long*` lplReturnCode |
| 47 | `GetStateAutoDetectEtherNode` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wNetworkNumber, in `ushort` wStationNumber, out `long*` lpbStateFlg, out `long*` lplNodeCount, out `long*` lplReturnCode |
| 48 | `AutoDetectEtherNode` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wNetworkNumber, in `ushort` wStationNumber, in `long` lNodeCount, out `_ST_GXW3_ETHER_NODE_INFO*` lpstEtherNodeInfo, out `long*` lplReturnCode |
| 49 | `CheckSupportSLMPFunction` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wNetworkNumber, in `ushort` wStationNumber, out `long*` lplSupport, out `long*` lplReturnCode |
| 50 | `GetCommunicationSettingForEthernet` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wNetworkNumber, in `ushort` wStationNumber, in `long` lWatchTime, in `BSTR` bstrDestIPAddress, in `long` lDestinationPortNumber, inout `ushort*` lpwGetTarget, out `ushort*` lpwPortNo, out `ulong*` lpdwTimeout, out `long*` lplReturnCode |
| 51 | `CompareDeviceInformationForEthernet` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wNetworkNumber, in `ushort` wStationNumber, in `long` lWatchTime, in `BSTR` bstrDestIPAddress, in `long` lDestinationPortNumber, in `ushort` wVendorCode, in `ulong` dwModelCode, in `ushort` wVersion, inout `ushort*` lpwCompareTarget, out `ushort*` lpwResult, out `long*` lplReturnCode |
| 52 | `GetParameterForEthernet` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wNetworkNumber, in `ushort` wStationNumber, in `long` lWatchTime, in `BSTR` bstrDestIPAddress, in `long` lDestinationPortNumber, inout `_ST_GXW3_ETHERNET_PARAMETER*` lpstParameter, out `long*` lplReturnCode |
| 53 | `SetParameterForEthernet` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wNetworkNumber, in `ushort` wStationNumber, in `long` lWatchTime, in `BSTR` bstrDestIPAddress, in `long` lDestinationPortNumber, in `_ST_GXW3_ETHERNET_PARAMETER*` lpstParameter, out `long*` lplReturnCode |
| 54 | `StartSetParameterForEthernet` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wNetworkNumber, in `ushort` wStationNumber, in `long` lWatchTime, in `BSTR` bstrDestIPAddress, in `long` lDestinationPortNumber, out `long*` lplReturnCode |
| 55 | `EndSetParameterForEthernet` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wNetworkNumber, in `ushort` wStationNumber, in `long` lWatchTime, in `BSTR` bstrDestIPAddress, in `long` lDestinationPortNumber, out `long*` lplReturnCode |
| 56 | `SLMPCommunicationOpen` | in `byte[32]` lpbCallID, out `long*` lplReturnCode |
| 57 | `SLMPCommunicationClose` | in `byte[32]` lpbCallID, out `long*` lplReturnCode |
| 58 | `RequestSetIPAdressForEthernet` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wNetworkNumber, in `ushort` wStationNumber, in `_ST_GXW3_ETHER_REQ_IPADD_INFO*` lpstEtherReqIPAddInfo, out `long*` lplReturnCode |
| 59 | `GetIQFSeriesMountData` | in `byte[32]` lpbCallID, in `long` bIsCommonCheck, out `_ST_IQF_MOUNT_INFO*` lpstIQFMountInfo, out `ulong*` lpdwEXError, out `long*` lplReturnCode |
| 60 | `LogonToPlc` | in `byte[32]` lpbCallID, out `long*` lplReturnCode |
| 61 | `GetPlcMode` | in `byte[32]` lpbCallID, out `long*` lplPlcMode, out `long*` lplReturnCode |
| 62 | `IsPlcOnline` | in `byte[32]` lpbCallID, out `long*` lpbIsOnline, out `long*` lpbIsSimulation, out `BSTR*` lpbstrPlcType, out `long*` lplReturnCode |
| 63 | `NeoWhoAreYouExt` | in `byte[32]` lpbCallID, in `long` lEntryFlag, in `long` lSelectFlag, in `long` lRmtPassFlag, out `ulong*` lpwCncttype, out `BSTR*` lpbstrCpuStr, out `long*` lplCpuCnt, out `long*` lplCpuNo, out `ushort*` lpwCpuSystem, out `ulong*` lplExtCpuCode, out `ushort*` lpwExtArea2, out `long*` lplReturnCode |
| 64 | `GetIQRSeriesMountDataExt` | in `byte[32]` lpbCallID, in `long` bIsCommonCheck, out `_ST_IQR_MOUNT_INFO_EX*` lpstIQRMountInfo, out `ulong*` lpdwEXError, out `long*` lplReturnCode |
| 65 | `MonitorAll` | in `byte[32]` lpbCallID, in `long` lMonitorAction, out `long*` lplReturnCode |
| 66 | `MonitorPOU` | in `byte[32]` lpbCallID, in `BSTR` bstrPOUName, in `BSTR` bstrFBInstanceName, in `BSTR` bstrTargetLocation, in `long` lMonitorAction, out `long*` lplReturnCode |
| 67 | `ReadBufferMemory` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `long` lStartOffset, in `long` lReadSize, out `byte*` lpucData, out `long*` lplReturnCode |
| 68 | `SendReceiveSLMPCommand` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wNetworkNumber, in `ushort` wStationNumber, in `ushort` wSendDataSize, in `byte*` lpucSendData, in `long` lRecvDataSize, out `ushort*` lpwRecvDataSize, out `byte*` lpucRecvData, out `long*` lplReturnCode |
| 69 | `ReadCCIEFieldSLPRadioBridgeSlaveInfo` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wNetworkNumber, in `ushort` wStationNumber, in `ushort` wBridgeStationNumber, in `ushort` wSlaveUnitID, out `byte**` lppucUnitInfo, out `ushort*` lpwBridgeErrorCode, out `long*` lplReturnCode |
| 70 | `CheckCCIEFieldSLPRadioBridgeUnitReady` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wNetworkNumber, in `ushort` wStationNumber, in `ushort` wBridgeStationNumber, out `long*` lpbReady, out `ushort*` lpwBridgeErrorCode, out `long*` lplReturnCode |
| 71 | `ReadCCIEFieldSLPRadioBridgeSlaveParameter` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wNetworkNumber, in `ushort` wStationNumber, in `ushort` wBridgeStationNumber, in `ushort` wSlaveUnitID, in `ushort` wParameterCount, in `ushort*` lpwTargetParameterArray, out `ushort*` lpwReadParameterCount, out `ushort**` lppwReadParameterArray, out `ushort**` lppwReadParameterSizeArray, out `byte**` lppucReadParameterDataArray, out `ushort*` lpwBridgeErrorCode, out `long*` lplReturnCode |
| 72 | `WriteCCIEFieldSLPRadioBridgeSlaveParameter` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wNetworkNumber, in `ushort` wStationNumber, in `ushort` wBridgeStationNumber, in `ushort` wSlaveUnitID, in `ushort` wParameterCount, in `ushort*` lpwTargetParameterArray, in `ushort*` lpwWriteParameterSizeArray, in `byte*` lpucWriteParameterDataArray, out `ushort*` lpwBridgeErrorCode, out `long*` lplReturnCode |
| 73 | `ReadMonitorDataForCCLinkIEFToSLPRadio` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wNetworkNumber, in `ushort` wStationNumber, in `ushort` wBridgeStationNumber, in `ushort` wStationSubID, out `_ST_SLPRADIOBRIDGEMONDATA*` lpstBridgeMonData, out `_ST_SLPRADIOMONDATA*` lpstSLPRadioMonData, out `long*` lplReturnCode |
| 74 | `CreateASLINKPack` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `long` bRecognition, out `ushort*` lpwConnectCount, out `ushort*` lpwErrorCount, out `ushort*` lpwArarmCount, out `_ST_GXW3_ASLINKMONDATALIST_BASE*` lpstAsLinkArray, out `ulong*` lpdwEXError, out `ulong*` lpdwStatus, out `ulong*` lpdwRequestAutoAddressError, out `long*` lplReturnCode |
| 75 | `CheckASLINKMasterReady` | in `byte[32]` lpbCallID, in `ushort` wIONumber, out `long*` lpbReady, out `ushort*` lpwMasterErrorCode, out `long*` lplReturnCode |
| 76 | `ReadASLINKSlaveParameter` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wUnitID, out `ulong*` lpdwDataSize, out `ushort**` lpwSlaveInfoArray, out `ushort*` lpwMasterErrorCode, out `long*` lplReturnCode |
| 77 | `WriteASLINKSlaveParameter` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wUnitID, in `ulong` dwDataSize, in `_ST_GXW3_ASLINK_WRITE_PARAM*` lpstWriteParamArray, out `ushort*` lpwMasterErrorCode, out `long*` lplReturnCode |
| 78 | `ReadASLINKSlaveInfo` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wUnitID, in `ulong` dwDataType, out `ulong*` lpdwDataSize, out `ulong**` lpdwSlaveInfoArray, out `ushort*` lpwMasterErrorCode, out `long*` lplReturnCode |
| 79 | `RequestAutoDetectCCIEFBasicNode` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wNetworkNumber, in `ushort` wStationNumber, out `long*` lplReturnCode |
| 80 | `SPBufferReadforCCIEFieldSlave` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wUnitCode, out `_ST_GXW3_CCLINKIEFSLAVEMONLIST_BASE*` lpstCCLinkIEFieldArray, out `long*` lplReturnCode |
| 81 | `GetErrorMessage` | in `byte[32]` lpbCallID, in `ulong` dwErrorCode, out `BSTR*` lpszErrorMessage, out `long*` lplReturnCode |
| 82 | `CheckSupportCCIEFBasicFunction` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wNetworkNumber, in `ushort` wStationNumber, out `long*` lplSupport, out `long*` lplReturnCode |
| 83 | `GetAllFileListForLFN` | in `byte[32]` lpbCallID, inout `BSTR*` lpszDirectoryName, out `_ST_GXW3_FILELIST_LFNDUMW**` lpStFileList_DUMW, out `long*` lplFileCount, out `long*` lplReturnCode |
| 84 | `SetDriveData` | in `byte[32]` lpbCallID, in `ushort` wDriveNo, out `long*` lplReturnCode |
| 85 | `DeviceReadOpen` | in `byte[32]` lpbCallID, out `long*` lplReturnCode |
| 86 | `DeviceReadRun` | in `byte[32]` lpbCallID, in `long` lErrorCheck, in `ulong` dwBitLength, in `ulong` dwWordLength, in `ulong` dwDWordLength, in `ulong` dwQWordLength, in `ushort*` lpszBitDevice, in `ushort*` lpszWordDevice, in `ushort*` lpszDWordDevice, in `ushort*` lpszQWordDevice, out `ushort*` lpwBitValue, out `ushort*` lpwWordValue, out `ulong*` lpdwDWordValue, out `uint64*` lpullQWordValue, out `long*` lplReturnCode |
| 87 | `DeviceReadClose` | in `byte[32]` lpbCallID, out `long*` lplReturnCode |
| 88 | `DeviceWriteOpen` | in `byte[32]` lpbCallID, out `long*` lplReturnCode |
| 89 | `DeviceWriteRun` | in `byte[32]` lpbCallID, in `ulong` dwBitLength, in `ulong` dwWordLength, in `ulong` dwDWordLength, in `ulong` dwQWordLength, in `ushort*` lpszBitDevice, in `ushort*` lpszWordDevice, in `ushort*` lpszDWordDevice, in `ushort*` lpszQWordDevice, in `ushort*` lpwBitValue, in `ushort*` lpwWordValue, in `ulong*` lpdwDWordValue, in `uint64*` lpullQWordValue, out `long*` lplReturnCode |
| 90 | `DeviceWriteClose` | in `byte[32]` lpbCallID, out `long*` lplReturnCode |
| 91 | `CheckBackupRestoreForCCLinkIEF` | in `byte[32]` lpbCallID, out `long*` lplSupport, out `long*` lplReturnCode |
| 92 | `CheckBackupRestoreForCCLink` | in `byte[32]` lpbCallID, out `long*` lplSupport, out `long*` lplReturnCode |
| 93 | `CheckBackupRestoreForASLINK` | in `byte[32]` lpbCallID, out `long*` lplSupport, out `long*` lplReturnCode |
| 94 | `SPBufferReadforCCLinkSlave` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `long` lMasterMode, out `ushort*` lpwConnectCount, out `_ST_GXW3_CCLINKSLAVEMONLIST_BASE2*` lpstCcLinkSlaveArray, out `long*` lplReturnCode |
| 95 | `SPBufferReadforASLINK` | in `byte[32]` lpbCallID, in `ushort` wIONumber, out `ushort*` lpwConnectCount, out `ushort*` lpwErrorCount, out `ushort*` lpwArarmCount, out `_ST_GXW3_ASLINKMONDATALIST_BASE*` lpstAsLinkArray, out `long*` lplReturnCode |
| 96 | `UploadProject` | in `byte[32]` lpbCallID, in `long` lDriveNo, in `ulong` dwFileTypes, in `BSTR` bstrPassword, out `long*` lplDNaviErrorCode, out `long*` lplReturnCode |
| 97 | `GetCCLinkMountDataFromBuffMem` | in `byte[32]` lpbCallID, in `ushort` wIONumber, out `_ST_GXW3_CCLINK_MOUNT_INFO*` lpstCCLinkMountInfo, out `_ST_GXW3_CCLINK_UNIT_INFO*` lpstCCLinkUnitInfo, out `ulong*` lpdwEXError, out `long*` lplReturnCode |
| 98 | `CheckCCLinkASLINKBridgeUnitReady` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wStationNumber, out `long*` lpbReady, out `ushort*` lpwBridgeErrorCode, out `long*` lplReturnCode |
| 99 | `ReadCCLinkASLINKBridgeSlaveInfo` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wStationNumber, in `ushort` wSlaveUnitID, out `ushort**` lppwUnitInfo, out `ushort*` lpwBridgeErrorCode, out `long*` lplReturnCode |
| 100 | `ReadCCLinkASLINKBridgeSlaveParameter` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wStationNumber, in `ushort` wSlaveUnitID, in `ushort` wParameterCount, in `ushort*` lpwTargetParameterArray, out `ushort**` lppwReadParameterArray, out `ushort*` lpwBridgeErrorCode, out `long*` lplReturnCode |
| 101 | `WriteCCLinkASLINKBridgeSlaveParameter` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wStationNumber, in `ushort` wSlaveUnitID, in `ushort` wParameterCount, in `ushort*` lpwTargetParameterArray, in `ushort*` lpwWriteParameterArray, out `ushort*` lpwBridgeErrorCode, out `long*` lplReturnCode |
| 102 | `CanExecuteAutoDetectForCCLinkASLINKBridge` | in `byte[32]` lpbCallID, in `ushort` wIONumber, out `ulong*` lpdwEXError, out `long*` lplReturnCode |
| 103 | `ReadMonitorDataForCCLinkToASLINK` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `long` lStationNumber, in `ushort` wStationSubID, out `ushort*` lpwConnectCount, out `ushort*` lpwErrorCount, out `ushort*` lpwArarmCount, inout `_ST_GXW3_ASLINKMONDATALIST_BASE*` lpstAsLinkArray, out `long*` lplReturnCode |
| 104 | `GetWorkDevice99Supportflags` | in `byte[32]` lpbCallID, in `ushort` wVolNo, out `ushort*` lpwSupport, out `long*` lplReturnCode |
| 105 | `VerifyCheckCodeForEthernet` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wNetworkNumber, in `ushort` wStationNumber, in `long` lWatchTime, in `BSTR` bstrDestIPAddress, in `long` lDestinationPortNumber, in `ushort` wFileSize, in `byte*` lpbyFileName, in `ulong` dwCheckCode, out `long*` lplReturnCode |
| 106 | `GetOutputMapFileNameForEthernet` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wNetworkNumber, in `ushort` wStationNumber, in `long` lWatchTime, in `BSTR` bstrDestIPAddress, in `long` lDestinationPortNumber, in `ushort*` lpwFileSize, in `byte*` lpbyFileName, out `long*` lplReturnCode |
| 107 | `GetOutPutAddressFileForEthernet` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wNetworkNumber, in `ushort` wStationNumber, in `long` lWatchTime, in `BSTR` bstrDestIPAddress, in `long` lDestinationPortNumber, in `ushort` wFileNameSize, in `byte*` lpbyFileName, inout `ulong*` lpdwReadDataSize, out `byte*` lpbyReadData, out `long*` lplReturnCode |
| 108 | `RequestReadStatus2ForEthernet` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wNetworkNumber, in `ushort` wStationNumber, out `long*` lplReturnCode |
| 109 | `GetStatusForEthernet` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wNetworkNumber, in `ushort` wStationNumber, out `_ST_GXW3_ETHER_STATUS_INFO*` lpstEtherStatusInfo, out `long*` lplReturnCode |
| 110 | `GetCCLinkIEFieldRefreshDeviceStringList` | in `byte[32]` lpbCallID, in `ushort` wUnitCount, inout `_ST_UNIT_REFRESH_DEVICE*` lpstDeviceList, out `long*` lplReturnCode |
| 111 | `GetCCLinkIEFieldConfigList` | in `byte[32]` lpbCallID, out `ushort*` lpwUnitCount, out `_ST_CONFIG_DATA**` lpstConfigDataList, out `long*` lplReturnCode |
| 112 | `ExecuteSLMPCommandEX` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wNetworkNumber, in `ushort` wStationNumber, in `ushort` wSLMPStationNumber, in `ushort` wCommand, in `ushort` wSubCommand, in `ulong` dwReqDataSize, in `byte*` lpbyReqData, in `ulong` dwResDataSize, out `ulong*` lpdwReceiveResDataSize, out `byte**` lpbyResData, out `ushort*` lpwPDURetCode, out `long*` lplReturnCode |
| 113 | `ReadStatusForEthernet` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wNetworkNumber, in `ushort` wStationNumber, in `long` lWatchTime, in `BSTR` bstrDestIPAddress, in `long` lDestinationPortNumber, out `ushort*` lpwStatusCode, out `long*` lplReturnCode |
| 114 | `GetCCIENexusRefreshParam` | in `byte[32]` lpbCallID, in `ushort` wIONumber, out `ulong*` lpdwRefreshDeviceParamSize, out `_ST_GXW3_TENSO_REF_CCIE_FIELD**` lpstRefreshDeviceParamAry, out `long*` lplReturnCode |
| 115 | `GetCCIENexusRefreshDeviceSetting` | in `byte[32]` lpbCallID, in `ushort` wIONumber, out `ulong*` lpdwRefreshDeviceSettingSize, out `_ST_GXW3_NETREF_CCIE_NEXUS_CONFIG**` lpstRefreshDeviceSettingAry, out `long*` lplReturnCode |
| 116 | `GetCCIENexusConfig` | in `byte[32]` lpbCallID, in `ushort` wIONumber, out `ulong*` lpdwConfigDataArraySize, out `byte**` lpbyConfigDataArray, out `long*` lplReturnCode |
| 117 | `ReadCCIENexusInfo` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wStationNumber, in `ulong` dwInfoType, out `ulong*` lpdwUnitInfoSize, out `ulong**` lpdwUnitInfoArray, out `long*` lplReturnCode |
| 118 | `ReadCCIENexusRefreshDevice` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wStationNumber, in `ulong` dwRefreshDeviceType, in `ulong` dwRefreshDeviceAddress, in `ulong` dwDataSize, out `ushort*` lpwData, out `long*` lplReturnCode |
| 119 | `WriteCCIENexusRefreshDevice` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wStationNumber, in `ulong` dwRefreshDeviceType, in `ulong` dwRefreshDeviceAddress, in `ulong` dwDataSize, in `ushort*` lpwData, out `long*` lplReturnCode |
| 120 | `GetCCIENexusMountData` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wNetworkNumber, in `ushort` wStationNumber, out `_STCCIEN_UNIT_INFO*` lpstCCIENUnitInfo, out `ulong*` lpdwEXError, out `long*` lplReturnCode |
| 121 | `ReadCCIENexusUnitInfo` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wStationNumber, in `BSTR` bstrDestIPAddress, in `long` lDestinationPortNumber, out `_ST_GX3_CCIE_NEXUS_SLAVE_UNIT_INFO*` lpstSlaveUnitInfo, out `long*` lplReturnCode |
| 122 | `GetCCIEFMountDataForNexus` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wNetworkNumber, in `ushort` wStationNumber, out `_STCCIEF_MOUNT_INFO*` lpstCCIEFMountInfo, out `_STCCIEF_UNIT_INFO*` lpstCCIEFUnitInfo, out `ulong*` lpdwEXError, out `long*` lplReturnCode |
| 123 | `ExecuteSLMPCommandForNexus` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wStationNumber, in `long` lWatchTime, in `BSTR` bstrDestIPAddress, in `long` lDestinationPortNumber, in `ushort` wCommand, in `ushort` wSubCommand, in `ulong` dwReqDataSize, in `byte*` lpbyReqData, in `ulong` dwResDataSize, out `ulong*` lpdwReceiveResDataSize, out `byte**` lpbyResData, out `ushort*` lpwPDURetCode, out `long*` lplReturnCode |
| 124 | `ExecuteSLMPCommandEXForNexus` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wNetworkNumber, in `ushort` wStationNumber, in `ushort` wSLMPStationNumber, in `long` lWatchTime, in `BSTR` bstrDestIPAddress, in `long` lDestinationPortNumber, in `ushort` wCommand, in `ushort` wSubCommand, in `ulong` dwReqDataSize, in `byte*` lpbyReqData, in `ulong` dwResDataSize, out `ulong*` lpdwReceiveResDataSize, out `byte**` lpbyResData, out `ushort*` lpwPDURetCode, out `long*` lplReturnCode |
| 125 | `SPBufferReadforASLINKExt` | in `byte[32]` lpbCallID, in `ushort` wIONumber, out `ushort*` lpwConnectCount, out `ushort*` lpwErrorCount, out `ushort*` lpwArarmCount, out `_ST_GXW3_ASLINKMONDATALISTEXT_BASE*` lpstAsLinkArray, out `long*` lplReturnCode |
| 126 | `CheckCCIEFieldASLINKBridgeUnitReady` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wNetworkNumber, in `ushort` wStationNumber, in `ushort` wBridgeStationNumber, out `long*` lpbReady, out `ushort*` lpwBridgeErrorCode, out `long*` lplReturnCode |
| 127 | `ReadCCIEFieldASLINKBridgeSlaveInfo` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wNetworkNumber, in `ushort` wStationNumber, in `ushort` wBridgeStationNumber, in `ushort` wSlaveUnitID, out `ushort**` lppwUnitInfo, out `ushort*` lpwBridgeErrorCode, out `long*` lplReturnCode |
| 128 | `ReadCCIEFieldASLINKBridgeSlaveParameter` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wNetworkNumber, in `ushort` wStationNumber, in `ushort` wBridgeStationNumber, in `ushort` wSlaveUnitID, in `ushort` wParameterCount, in `ushort*` lpwTargetParameterArray, out `ushort**` lppwReadParameterArray, out `ushort*` lpwBridgeErrorCode, out `long*` lplReturnCode |
| 129 | `WriteCCIEFieldASLINKBridgeSlaveParameter` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wNetworkNumber, in `ushort` wStationNumber, in `ushort` wBridgeStationNumber, in `ushort` wSlaveUnitID, in `ushort` wParameterCount, in `ushort*` lpwTargetParameterArray, in `ushort*` lpwWriteParameterArray, out `ushort*` lpwBridgeErrorCode, out `long*` lplReturnCode |
| 130 | `ReadMonitorDataForCCLinkIEFToASLINK` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wNetworkNumber, in `ushort` wStationNumber, in `ushort` wBridgeStationNumber, in `ushort` wStationSubID, out `ushort*` lpwConnectCount, out `ushort*` lpwErrorCount, out `ushort*` lpwArarmCount, inout `_ST_GXW3_ASLINKMONDATALIST_BASE*` lpstAsLinkArray, out `long*` lplReturnCode |
| 131 | `GetCCIENexusMountDataEx` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wNetworkNumber, in `ushort` wStationNumber, in `ushort` wOption, out `_STCCIEN_UNIT_INFO_EX*` lpstCCIENUnitInfo, out `ulong*` lpdwEXError, out `long*` lplReturnCode |
| 132 | `GetCCIENexusMountDataEx2` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wNetworkNumber, in `ushort` wStationNumber, in `ushort` wOption, out `_STCCIEN_UNIT_INFO_EX2*` lpstCCIENUnitInfo, out `ulong*` lpdwEXError, out `long*` lplReturnCode |
| 133 | `ExecuteSLMPCommand6EFrame` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wNetworkNumber, in `ushort` wStationNumber, in `ushort` wSLMPStationNumber, in `ushort` wSLMPStationExNumber, in `ushort` wSLMPMultiDropNumber, in `long` lWatchTime, in `BSTR` bstrDestIPAddress, in `long` lDestinationPortNumber, in `ushort` wCommand, in `ushort` wSubCommand, in `ulong` dwReqDataSize, in `byte*` lpbyReqData, in `ulong` dwResDataSize, out `ulong*` lpdwReceiveResDataSize, out `byte**` lpbyResData, out `ushort*` lpwPDURetCode, out `long*` lplReturnCode |
| 134 | `UpdateFirmware` | in `byte[32]` lpbCallID, in `_ST_FWUP_DATA*` lpstFwupList, in `ushort` wFwupListCount, in `long` bIsFwupdateReset, out `_ST_FWUP_STATUS**` lpstFwupStatus, out `long*` lplReturnCode |
| 135 | `GetTSNUnitVersion` | in `byte[32]` lpbCallID, in `ushort` wIONumber, out `ushort*` lpwPort1Version, out `ushort*` lpwPort2Version |
| 136 | `CreateASLINKPackForCCIETSNToASLINK` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wNetworkNumber, in `ushort` wStationNumber, in `ushort` wBridgeStationNumber, in `BSTR` bstrDestIPAddress, in `long` lDestinationPortNumber, in `long` bRecognition, out `ushort*` lpwConnectCount, out `ushort*` lpwErrorCount, out `ushort*` lpwArarmCount, out `_ST_GXW3_TSNASLINKDATALIST_BASE*` lpstAsLinkArray, out `ulong*` lpdwEXError, out `ulong*` lpdwStatus, out `ulong*` lpdwRequestAutoAddressError, out `ulong*` lpdwRequestAutoAddressAlarm, out `long*` lplReturnCode |
| 137 | `CheckCCIETSNASLINKBridgeUnitReady` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wNetworkNumber, in `ushort` wStationNumber, in `ushort` wBridgeStationNumber, out `long*` lpbReady, out `ushort*` lpwBridgeAlarmCode, out `ushort*` lpwBridgeErrorCode, out `long*` lplReturnCode |
| 138 | `ReadCCIETSNASLINKBridgeSlaveInfo` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wNetworkNumber, in `ushort` wStationNumber, in `ushort` wBridgeStationNumber, in `BSTR` bstrDestIPAddress, in `long` lDestinationPortNumber, in `ushort` wSlaveUnitID, out `_ST_GXW3_TSNASLINKDATA_BASE*` lpstAslinkData, out `ushort*` lpwBridgeAlarmCode, out `ushort*` lpwBridgeErrorCode, out `long*` lplReturnCode |
| 139 | `ReadCCIETSNASLINKBridgeSlaveParameter` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wNetworkNumber, in `ushort` wStationNumber, in `ushort` wBridgeStationNumber, in `ushort` wSlaveUnitID, in `ushort` wParameterCount, in `ushort*` lpwTargetParameterArray, out `ushort**` lppwReadParameterArray, out `ushort*` lpwBridgeAlarmCode, out `ushort*` lpwBridgeErrorCode, out `long*` lplReturnCode |
| 140 | `WriteCCIETSNASLINKBridgeSlaveParameter` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wNetworkNumber, in `ushort` wStationNumber, in `ushort` wBridgeStationNumber, in `ushort` wSlaveUnitID, in `ushort` wParameterCount, in `ushort*` lpwTargetParameterArray, in `ushort*` lpwWriteParameterArray, out `ushort*` lpwBridgeAlarmCode, out `ushort*` lpwBridgeErrorCode, out `long*` lplReturnCode |
| 141 | `ReadMonitorDataForCCIETSNToASLINK` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wNetworkNumber, in `ushort` wStationNumber, in `ushort` wBridgeStationNumber, in `ushort` wStationSubID, out `ushort*` lpwConnectCount, out `ushort*` lpwErrorCount, out `ushort*` lpwArarmCount, inout `_ST_GXW3_ASLINKMONDATALISTEXT_BASE*` lpstAsLinkArray, out `long*` lplReturnCode |
| 142 | `Download` | in `byte[32]` lpbCallID, in `long` lWriteMode, in `ulong` dwPlcFileDataSize, in `_ST_PLC_FILE_DATA*` lpstPlcFileDataList, out `long*` lplReturnCode |
| 143 | `SetPlcRunStatus` | in `byte[32]` lpbCallID, in `ushort` wTarget, in `ushort` wPlcStatus, in `long` lNetNo, in `long` lGroupNo, in `long` lClearMode, in `long` lSignalMode, out `long*` lplReturnCode |
| 144 | `BeforeCreateASLINKPackForCCIETSNToASLINK` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wNetworkNumber, in `ushort` wStationNumber, in `ushort` wBridgeStationNumber, in `long` bRecognition, out `ulong*` lpdwEXError, out `ulong*` lpdwStatus, out `ulong*` lpdwRequestAutoAddressError, out `ulong*` lpdwRequestAutoAddressAlarm, out `long*` lplReturnCode |
| 145 | `GetCCIENexusMountDataEx3` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wNetworkNumber, in `ushort` wStationNumber, in `ushort` wOption, out `_STCCIEN_UNIT_INFO_EX3*` lpstCCIENUnitInfo, out `ulong*` lpdwEXError, out `long*` lplReturnCode |
| 146 | `GetCCIENexusMountDataEx4` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wNetworkNumber, in `ushort` wStationNumber, in `ushort` wOption, out `_STCCIEN_UNIT_INFO_EX4*` lpstCCIENUnitInfo, out `ulong*` lpdwEXError, out `long*` lplReturnCode |
| 147 | `GetCCIETSNSupportInfo` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wNetworkNumber, in `ushort` wStationNumber, out `long*` lplSupportInfoCount, out `ushort**` lppwSupportInfoArray, out `long*` lplReturnCode |
| 148 | `GetErrorInfoList` | in `byte[32]` lpbCallID, in `BSTR` bstrUnitName, in `ulong` dwIONum, in `ulong` dwSlot, out `ulong*` lpdwDataSize, out `byte**` lpbyData, out `long*` lplReturnCode |
| 149 | `GetEventHistoryList` | in `byte[32]` lpbCallID, in `ulong` dwIONum, in `ulong` dwSlot, out `ulong*` lpdwDataSize, out `byte**` lpbyData, out `long*` lplReturnCode |
| 150 | `GetUnitInfoListOnline` | in `byte[32]` lpbCallID, in `BSTR` bstrUnitName, in `ulong` dwIONum, in `ulong` dwSlot, out `ulong*` lpdwDataSize, out `byte**` lpbyData, out `long*` lplReturnCode |
| 151 | `GetMountData` | in `byte[32]` lpbCallID, out `ulong*` lpdwDataSize, out `byte**` lpbyData, out `long*` lplReturnCode |
| 152 | `GetCCIENexusMountDataEx5` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wNetworkNumber, in `ushort` wStationNumber, in `ushort` wSlaveStationNumber, in `ushort` wOption, out `_STCCIEN_UNIT_INFO_EX5*` lpstCCIENUnitInfo, out `ulong*` lpdwEXError, out `long*` lplReturnCode |
| 153 | `SetIPAddressForTSN` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wNetworkNumber, in `ushort` wStationNumber, in `ushort` wSLMPStationNumber, in `ushort` wSLMPStationExNumber, in `ushort` wSLMPMultiDropNumber, in `long` lWatchTime, in `byte[6]` lpucDestMACAddress, in `_ST_GXW3_CCIENEXUS_SET_IPADD_INFO*` lpstSetIPAddInfo, out `long*` lplReturnCode |
| 154 | `SetNodeIndicationForTSN` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wNetworkNumber, in `ushort` wStationNumber, in `ushort` wSLMPStationNumber, in `ushort` wSLMPStationExNumber, in `ushort` wSLMPMultiDropNumber, in `long` lWatchTime, in `byte[6]` lpucDestMACAddress, in `ushort` wDisplayIndication, out `long*` lplReturnCode |
| 155 | `CheckSLMPCommandUseEX` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wNetworkNumber, in `ushort` wStationNumber, out `long*` lpbIsPossibleToUseSLMP, out `long*` lplReturnCode |
| 156 | `ReadCCIETSNFieldBridgeInfo` | in `byte[32]` lpbCallID, in `ushort` wTSNIONumber, in `ushort` wTSNNetworkNumber, in `ushort` wTSNStationNumber, in `ushort` wTSNBridgeStationNumber, in `long` lWatchTime, in `BSTR` bstrDestIPAddress, in `long` lDestinationPortNumber, in `ushort` wStationNumber, in `ulong` dwInfoType, out `ulong*` lpdwUnitInfoSize, out `ulong**` lpdwUnitInfoArray, out `long*` lplReturnCode |
| 157 | `ReadCCIETSNFieldBridgeSlaveUnitInfo` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wNetworkNumber, in `ushort` wStationNumber, out `ulong*` lpdwSlaveUnitInfoSize, out `_ST_GX3_CCIE_FIELD_SLAVE_UNIT_INFO_WRAP**` lpstSlaveUnitInfoArray, out `long*` lplReturnCode |
| 158 | `GetCCIETSNFieldBridgeMountData` | in `byte[32]` lpbCallID, in `ushort` wTSNIONumber, in `ushort` wTSNNetworkNumber, in `ushort` wFieldNetworkNumber, in `ushort` wTSNStationNumber, in `ushort` wTSNBridgeStationNumber, in `ushort` wFieldBridgeStationNumber, in `long` lWatchTime, in `BSTR` bstrDestIPAddress, in `long` lDestinationPortNumber, out `_STCCIEF_MOUNT_INFO*` lpstCCIEFMountInfo, out `_STCCIEF_UNIT_INFO*` lpstCCIEFUnitInfo, out `ulong*` lpdwEXError, out `long*` lplReturnCode |
| 159 | `ExecuteSLMPCommandEX2` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wSLMPIONumber, in `ushort` wNetworkNumber, in `ushort` wSLMPNetworkNumber, in `ushort` wStationNumber, in `ushort` wSLMPStationNumber, in `ushort` wCommand, in `ushort` wSubCommand, in `ulong` dwReqDataSize, in `byte*` lpbyReqData, in `ulong` dwResDataSize, out `ulong*` lpdwReceiveResDataSize, out `byte**` lpbyResData, out `ushort*` lpwPDURetCode, out `long*` lplReturnCode |
| 160 | `UploadExt` | in `byte[32]` lpbCallID, in `ulong` dwPlcFileDataSize, in `_ST_PLC_FILE_DATA*` lpstPlcFileDataList, in `BSTR` bstrProjectPassword, out `long*` lplReturnCode |
| 161 | `UploadProjectExt` | in `byte[32]` lpbCallID, in `long` lDriveNo, in `ulong` dwFileTypes, in `BSTR` bstrPassword, in `BSTR` bstrProjectPassword, out `long*` lplDNaviErrorCode, out `long*` lplReturnCode |
| 162 | `GetM2GSeriesMountData` | in `byte[32]` lpbCallID, in `long` bIsCommonCheck, out `_ST_M2G_MOUNT_INFO*` lpstM2GMountInfo, out `ulong*` lpdwEXError, out `long*` lplReturnCode |
| 163 | `SPBufferReadforASLINKV2` | in `byte[32]` lpbCallID, in `ushort` wIONumber, out `ushort*` lpwConnectCount, out `ushort*` lpwErrorCount, out `ushort*` lpwAlarmCount, out `_ST_GXW3_ASLINKV2MONDATALIST_BASE*` lpstAsLinkArray, out `long*` lplReturnCode |
| 164 | `BeforeCreateASLINKV2Pack` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `long` bRecognition, out `ulong*` lpdwEXError, out `ulong*` lpdwStatus, out `ulong*` lpdwRequestAutoAddressError, out `long*` lplReturnCode |
| 165 | `CreateASLINKV2Pack` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `long` bRecognition, out `ushort*` lpwConnectCount, out `ushort*` lpwErrorCount, out `ushort*` lpwAlarmCount, out `_ST_GXW3_ASLINKV2MONDATALIST_BASE*` lpstAsLinkArray, out `ulong*` lpdwEXError, out `ulong*` lpdwStatus, out `ulong*` lpdwRequestAutoAddressError, out `long*` lplReturnCode |
| 166 | `CheckASLINKV2MasterReady` | in `byte[32]` lpbCallID, in `ushort` wIONumber, out `long*` lpbReady, out `ushort*` lpwMasterErrorCode, out `long*` lplReturnCode |
| 167 | `ReadASLINKV2RemoteInfo` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wUnitID, in `ulong` dwDataType, out `ulong*` lpdwDataSize, out `ulong**` lpdwRemoteInfoArray, out `ushort*` lpwMasterErrorCode, out `long*` lplReturnCode |
| 168 | `ReadASLINKV2RemoteParameter` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wUnitID, out `ulong*` lpdwDataSize, out `ushort**` lpwRemoteInfoArray, out `ushort*` lpwMasterErrorCode, out `long*` lplReturnCode |
| 169 | `WriteASLINKV2RemoteParameter` | in `byte[32]` lpbCallID, in `ushort` wIONumber, in `ushort` wUnitID, in `ulong` dwDataSize, in `_ST_GXW3_ASLINKV2_WRITE_PARAM*` lpstWriteParamArray, out `ushort*` lpwMasterErrorCode, out `long*` lplReturnCode |

## 产品/枚举（Product） — `IGXW3CallProduct`

coclass `GXW3CallProduct` ｜ IID `7ad9a457-0428-4b0d-9bb0-7dd3267821f6` ｜ CLSID `8da501e2-a5c2-48f5-9e18-b396fe88c5dc` ｜ **14 个业务方法**（vtable 从 7 起）

| vtbl | 方法 | 参数 |
|---:|---|---|
| 7 | `Initialize` | in `IUnknown*` lpCommandSender |
| 8 | `GetODeviceKind` | in `_ST_GXW3_DEVNAME*` lpstDeviceName, out `short*` lpsKind, out `long*` lplReturnCode |
| 9 | `GetPlcSeriesList` | in `byte[32]` lpbCallID, in `ushort` wTimeOut, out `ulong*` lpdwPlcSeriesSize, out `ST_PRODUCT_INFO**` lpstPlcSeriesArray, out `long*` lplReturnCode |
| 10 | `GetPlcTypeList` | in `byte[32]` lpbCallID, in `ulong` dwPlcSeries, in `ushort` wTimeOut, out `ulong*` lpdwPlcTypeSize, out `ST_PRODUCT_INFO**` lpstPlcTypeArray, out `long*` lplReturnCode |
| 11 | `GetLanguageTypeList` | in `byte[32]` lpbCallID, in `ulong` dwPlcType, in `ushort` wTimeOut, out `ulong*` lpdwLanguageTypeSize, out `ST_PRODUCT_INFO**` lpstLanguageTypeArray, out `long*` lplReturnCode |
| 12 | `GetCulture` | in `byte[32]` lpbCallID, in `ushort` wTimeOut, out `BSTR*` lpbstrCultureName, out `long*` lplReturnCode |
| 13 | `SetCulture` | in `byte[32]` lpbCallID, in `ushort` wTimeOut, in `BSTR` bstrCultureName, out `long*` lplReturnCode |
| 14 | `InitializeEX` | in `IUnknown*` lpCommandSender, in `BSTR` bstrCultureName |
| 15 | `GetOpenIFVersion` | out `long*` lplVersion |
| 16 | `DispHelpID` | in `byte[32]` lpbCallID, in `ushort` wTimeOut, in `BSTR` bstrHelpID, out `long*` lplReturnCode |
| 17 | `GetUnitDataList` | in `byte[32]` lpbCallID, in `ushort` wTimeOut, out `ulong*` lpdwUnitSize, out `_ST_UNIT_DATA**` lpstUnitDataList, out `long*` lplReturnCode |
| 18 | `GetOperationModeList` | in `byte[32]` lpbCallID, in `ulong` dwPlcType, in `ushort` wTimeOut, out `ulong*` lpdwOperationModeSize, out `ST_PRODUCT_INFO**` lpstOperationModeList, out `long*` lplReturnCode |
| 19 | `GetOperationModeListExt` | in `byte[32]` lpbCallID, in `ulong` dwPlcType, in `ushort` wTimeOut, out `ulong*` lpdwOperationModeSize, out `ST_PRODUCT_INFO_EX**` lpstOperationModeList, out `long*` lplReturnCode |
| 20 | `GetUnitDataListAll` | in `byte[32]` lpbCallID, in `ushort` wTimeOut, out `ulong*` lpdwUnitSize, out `_ST_UNIT_DATA**` lpstUnitDataList, out `long*` lplReturnCode |

## 会话（Session） — `IGXW3CallSession`

coclass `GXW3CallSession` ｜ IID `7ecae380-ec16-4562-a71b-3046455b5a7c` ｜ CLSID `6896a2ff-5f4e-4540-a167-00e220c5a521` ｜ **9 个业务方法**（vtable 从 7 起）

| vtbl | 方法 | 参数 |
|---:|---|---|
| 7 | `Initialize` | in `IUnknown*` lpCommandSender |
| 8 | `CheckSupport` | in `ulong` dwApiId |
| 9 | `ProjectOpen` | in `BSTR` bstrProjectPath, in `ushort` wTimeOut, in `long` lUserInterfaceMode, out `byte[32]` lpbCallID, out `long*` pbIsReadOnly, out `long*` lplReturnCode |
| 10 | `ProjectClose` | in `byte[32]` lpbCallID, in `long` lOption, out `long*` lplReturnCode |
| 11 | `IsSimulation` | in `byte[32]` lpbCallID, out `ulong*` lpdwStatus, out `long*` lplReturnCode |
| 12 | `Connect` | in `ushort` wTimeOut, out `byte[32]` lpbCallID, out `long*` lplReturnCode |
| 13 | `Disconnect` | in `byte[32]` lpbCallID, out `long*` lplReturnCode |
| 14 | `InitializeEX` | in `IUnknown*` lpCommandSender, in `BSTR` bstrCultureName |
| 15 | `Preload` | out `byte[32]` lpbCallID, out `long*` lplReturnCode |

## 视图（View） — `IGXW3CallView`

coclass `GXW3CallView` ｜ IID `8bc7e5ad-7b5d-443d-8bd7-08a098327080` ｜ CLSID `9b637eca-ad0c-44a8-a8dc-8d84aa631894` ｜ **26 个业务方法**（vtable 从 7 起）

| vtbl | 方法 | 参数 |
|---:|---|---|
| 7 | `Initialize` | in `IUnknown*` lpCommandSender |
| 8 | `InitializeEX` | in `IUnknown*` lpCommandSender, in `BSTR` bstrCultureName |
| 9 | `CreateNewProjectWithPasswordDialog` | in `BSTR` bstrProjectPath, in `BSTR` bstrDlgTitle, in `BSTR` bstrTitle, in `long` lSaveType, in `ulong` dwPlcSeries, in `ulong` dwPlcType, in `ulong` dwLanguageType, in `ushort` wTimeOut, in `long` lUserInterfaceMode, out `byte[32]` lpbCallID, out `long*` lplReturnCode |
| 10 | `OpenProjectWithPasswordDialog` | in `BSTR` bstrProjectPath, in `BSTR` bstrDlgTitle, in `ushort` wTimeOut, in `long` lUserInterfaceMode, out `byte[32]` lpbCallID, inout `long*` pbIsReadOnly, out `long*` lplReturnCode |
| 11 | `RenameProjectWithPasswordDialog` | in `BSTR` bstrProjectPath, in `BSTR` bstrDlgTitle, in `BSTR` bstrNewProjectName, in `ushort` wTimeOut, out `long*` lplReturnCode |
| 12 | `OpenConnectionSettingDialog` | in `byte[32]` lpbCallID, in `long` lDialogKind, in `long` lRouteCount, in `long*` plPcSideIF, out `ushort*` lpwChangeResult, out `long*` lplReturnCode |
| 13 | `OpenNewConnectionSettingDialog` | in `byte[32]` lpbCallID, in `ulong` dwPlcSeries, in `ulong` dwPlcType, in `long` lDialogKind, in `long` lRouteCount, in `long*` plPcSideIF, out `ushort*` lpwChangeResult, out `long*` lplReturnCode |
| 14 | `ShowPOUBody` | in `byte[32]` lpbCallID, in `BSTR` bstrPOUName, in `BSTR` bstrFBInstanceName, in `BSTR` bstrTargetLocation, out `long*` lplReturnCode |
| 15 | `ShowPOULabelList` | in `byte[32]` lpbCallID, in `BSTR` bstrPOUName, in `BSTR` bstrLabelName, out `long*` lplReturnCode |
| 16 | `ShowSFCActionBody` | in `byte[32]` lpbCallID, in `BSTR` bstrPOUName, in `BSTR` bstrActionName, in `BSTR` bstrTargetLocation, out `long*` lplReturnCode |
| 17 | `ShowSFCTransitionBody` | in `byte[32]` lpbCallID, in `BSTR` bstrPOUName, in `BSTR` bstrTransitionName, in `BSTR` bstrTargetLocation, out `long*` lplReturnCode |
| 18 | `ShowGlobalLabelList` | in `byte[32]` lpbCallID, in `BSTR` bstrLabelListName, in `BSTR` bstrLabelName, out `long*` lplReturnCode |
| 19 | `ShowSDT` | in `byte[32]` lpbCallID, in `BSTR` bstrSDTName, in `BSTR` bstrMemberName, out `long*` lplReturnCode |
| 20 | `ShowProjectExt` | in `byte[32]` lpbCallID, in `long` lShow, out `long*` lplReturnCode |
| 21 | `CreateNewProjectWithPasswordDialogExt` | in `BSTR` bstrProjectPath, in `BSTR` bstrDlgTitle, in `BSTR` bstrTitle, in `long` lSaveType, in `ulong` dwPlcSeries, in `ulong` dwPlcType, in `ulong` dwLanguageType, in `ushort` wTimeOut, in `long` lUserInterfaceMode, in `ulong` dwOperationMode, out `byte[32]` lpbCallID, out `long*` lplReturnCode |
| 22 | `ShowVerifyProjectDialog` | in `byte[32]` lpbCallID, in `BSTR` bstrProjectPath, out `long*` lplReturnCode |
| 23 | `ShowCPUParameter` | in `byte[32]` lpbCallID, out `long*` lplReturnCode |
| 24 | `ShowDiagnosticsDialog` | in `byte[32]` lpbCallID, in `long` lDiagnosticsDialog, out `long*` lplReturnCode |
| 25 | `RegisterLibrary` | in `byte[32]` lpbCallID, in `BSTR` bstrFilePath, out `long*` lplReturnCode |
| 26 | `UpdateLibrary` | in `byte[32]` lpbCallID, in `BSTR` bstrFilePath, out `long*` lplReturnCode |
| 27 | `DeleteLibrary` | in `byte[32]` lpbCallID, in `BSTR` bstrFilePath, out `long*` lplReturnCode |
| 28 | `ShowPOUBodyExt` | in `byte[32]` lpbCallID, in `BSTR` bstrPOUName, in `BSTR` bstrWorksheetName, in `BSTR` bstrFBInstanceName, in `BSTR` bstrTargetLocation, out `long*` lplReturnCode |
| 29 | `StartSimulator` | in `byte[32]` lpbCallID, in `long` lStartUpMode, out `long*` lplReturnCode |
| 30 | `StopSimulator` | in `byte[32]` lpbCallID, out `long*` lplReturnCode |
| 31 | `CreateNewProjectForTypeModelWithPasswordDialog` | in `BSTR` bstrProjectPath, in `BSTR` bstrDlgTitle, in `BSTR` bstrTitle, in `long` lSaveType, in `ulong` dwPlcSeries, in `ulong` dwPlcTypeModel, in `ulong` dwPlcAxisNum, in `ulong` dwNetworkType, in `ulong` dwLanguageType, in `ushort` wTimeOut, in `long` lOpenInterfaceMode, in `ulong` dwMode, out `byte[32]` lpbCallID, out `long*` lplReturnCode |
| 32 | `OpenNewConnectionSettingDialogForTypeModel` | in `byte[32]` lpbCallID, in `ulong` dwPlcSeries, in `ulong` dwPlcTypeModel, in `ulong` dwPlcAxisNum, in `long` lDialogKind, in `long` lRouteCount, out `long*` plPcSideIF, out `ushort*` lpwChangeResult, out `long*` lplReturnCode |

## 传送（Transmitter） — `IGXW3CallTransmitter`

coclass `GXW3CallTransmitter` ｜ IID `30ad5d25-deae-48e2-8959-d0a25e54170d` ｜ CLSID `538f4ca5-cc9d-4e21-aa5e-ae293cdeaf9a` ｜ **1 个业务方法**（vtable 从 7 起）

| vtbl | 方法 | 参数 |
|---:|---|---|
| 7 | `BroadcastSendData` | in `ULONG_PTR` ulCommandID, in `ulong` dwSize, in `byte*` lpData |

## 三、关键结构体

### `ST_PRODUCT_INFO` — 48 字节（pack 1）

| 字段 | 类型 |
|---|---|
| `dwID` | `ulong` |
| `wcNameStr` | `ushort[22]` |

### `ST_PRODUCT_INFO_EX` — 262 字节（pack 1）

| 字段 | 类型 |
|---|---|
| `dwID` | `ulong` |
| `wcNameStr` | `ushort[129]` |

### `_ST_OBJNAME` — 514 字节（pack 1）

| 字段 | 类型 |
|---|---|
| `wcNameStr` | `ushort[257]` |

### `_ST_GXW3_DEVNAME` — 20 字节（pack 1）

| 字段 | 类型 |
|---|---|
| `cDevCode` | `byte` |
| `cExtCode` | `byte` |
| `wDevNo` | `ushort` |
| `wExtNo` | `ushort` |
| `wDevModCmpst` | `ushort` |
| `wDevModInfo` | `ushort` |
| `ucExtModCmpst` | `byte` |
| `ucExtModInfo` | `byte` |
| `dwDevCIdxNo` | `ulong` |
| `dwExtCIdxNo` | `ulong` |

### `_ST_UNIT_DATA` — 214 字节（pack 1）

| 字段 | 类型 |
|---|---|
| `wSeries` | `ushort` |
| `wUnitCode` | `ushort` |
| `wExUnitCode` | `ushort` |
| `wOccupationSlotCount` | `ushort` |
| `wUnitKind` | `ushort` |
| `wUnitDetailKind` | `ushort` |
| `wIO` | `ushort` |
| `wcNameStr` | `ushort[100]` |

### `_ST_PLC_FILE_DATA` — 561 字节（pack 1）

| 字段 | 类型 |
|---|---|
| `wFileType` | `ushort` |
| `wcFileName` | `ushort[257]` |
| `lDriveNo` | `long` |
| `cFilePassword` | `char[33]` |
| `ullFileSize` | `uint64` |

### `_ST_CONNECTION_INFO` — 504 字节（pack 1）

| 字段 | 类型 |
|---|---|
| `stConnectionID` | `_ST_OBJID` |
| `stConnectionCommonData` | `_ST_CONNEC_COMMON_DATA` |
| `stConnectionProperty` | `_ST_CONNECTION_PROPERTY` |

`_ST_PLC_FILE_DATA` 特别说明：类型库按自然对齐算 568 字节，但原生侧按 **pack 1 读 561 字节**。
写这个结构体时必须按 561 字节布局，否则字段错位。

## 四、全部 120 个结构体索引

| 结构体 | 字段数 | 字节（pack 1） |
|---|---:|---:|
| `ST_PRODUCT_INFO` | 2 | 48 |
| `ST_PRODUCT_INFO_EX` | 2 | 262 |
| `_STCCIEC_MOUNT_INFO` | 2 | 968 |
| `_STCCIEC_STA_MOUNT_INFO` | 3 | 8 |
| `_STCCIEC_UNIT_INFO` | 6 | 12 |
| `_STCCIEF_MOUNT_INFO` | 17 | 3216 |
| `_STCCIEF_NETWORKCONFIG_INFO` | 5 | 10 |
| `_STCCIEF_OFFSETSIZE` | 2 | 4 |
| `_STCCIEF_STATION_INFO` | 3 | 8 |
| `_STCCIEF_STATION_INFO_ALL` | 5 | 516 |
| `_STCCIEF_UNIT_INFO` | 2 | 62438 |
| `_STCCIEN_STATION_INFO_ALL` | 10 | 41 |
| `_STCCIEN_STATION_INFO_ALL_EX` | 15 | 55 |
| `_STCCIEN_STATION_INFO_ALL_EX2` | 16 | 57 |
| `_STCCIEN_STATION_INFO_ALL_EX3` | 16 | 57 |
| `_STCCIEN_STATION_INFO_ALL_EX4` | 17 | 59 |
| `_STCCIEN_STATION_INFO_ALL_EX5` | 19 | 66 |
| `_STCCIEN_UNIT_INFO` | 3 | 10 |
| `_STCCIEN_UNIT_INFO_EX` | 3 | 10 |
| `_STCCIEN_UNIT_INFO_EX2` | 3 | 10 |
| `_STCCIEN_UNIT_INFO_EX3` | 3 | 10 |
| `_STCCIEN_UNIT_INFO_EX4` | 3 | 10 |
| `_STCCIEN_UNIT_INFO_EX5` | 3 | 10 |
| `_ST_CONFIG_DATA` | 5 | 16 |
| `_ST_CONNECTION_INFO` | 3 | 504 |
| `_ST_CONNECTION_INFO_ALL` | 2 | 1018 |
| `_ST_CONNECTION_PROPERTY` | 2 | 54 |
| `_ST_CONNECTION_PROPERTY_BIN` | 5 | 32 |
| `_ST_CONNEC_COMMON_DATA` | 52 | 402 |
| `_ST_DEVICE_NAME` | 4 | 6 |
| `_ST_ECMOPEN_W` | 32 | 128 |
| `_ST_FILE_PASSWORD` | 3 | 520 |
| `_ST_FWUP_DATA` | 2 | 516 |
| `_ST_FWUP_STATUS` | 4 | 14 |
| `_ST_GX3_CCIE_FIELD_SLAVE_UNIT_INFO_WRAP` | 12 | 76 |
| `_ST_GX3_CCIE_NEXUS_EXT_UNIT_INFO` | 4 | 10 |
| `_ST_GX3_CCIE_NEXUS_SLAVE_EXT_UNIT_INFO` | 6 | 64 |
| `_ST_GX3_CCIE_NEXUS_SLAVE_UNIT_INFO` | 10 | 73 |
| `_ST_GXW3_ASLINKMONDATAEXT_BASE` | 58 | 406 |
| `_ST_GXW3_ASLINKMONDATALISTEXT_BASE` | 2 | 8 |
| `_ST_GXW3_ASLINKMONDATALIST_BASE` | 2 | 8 |
| `_ST_GXW3_ASLINKMONDATA_BASE` | 54 | 126 |
| `_ST_GXW3_ASLINKV2MONDATALIST_BASE` | 2 | 8 |
| `_ST_GXW3_ASLINKV2MONDATA_BASE` | 57 | 386 |
| `_ST_GXW3_ASLINKV2_WRITE_PARAM` | 2 | 4 |
| `_ST_GXW3_ASLINK_WRITE_PARAM` | 2 | 4 |
| `_ST_GXW3_CCIENEXUS_SET_IPADD_INFO` | 14 | 164 |
| `_ST_GXW3_CCLINKIEFSLAVEMONDATA_BASE` | 9 | 34 |
| `_ST_GXW3_CCLINKIEFSLAVEMONLIST_BASE` | 2 | 8 |
| `_ST_GXW3_CCLINKSLAVEMONDATA_BASE2` | 9 | 754 |
| `_ST_GXW3_CCLINKSLAVEMONLIST_BASE2` | 2 | 8 |
| `_ST_GXW3_CCLINK_MOUNT_INFO` | 7 | 4288 |
| `_ST_GXW3_CCLINK_STA_MOUNT_INFO` | 17 | 64 |
| `_ST_GXW3_CCLINK_UNIT_INFO` | 6 | 18 |
| `_ST_GXW3_DEVNAME` | 10 | 20 |
| `_ST_GXW3_ETHERNET_PARAMETER` | 2 | 6 |
| `_ST_GXW3_ETHERNET_PARAMETER_BASE` | 3 | 8 |
| `_ST_GXW3_ETHER_NODE_BASE` | 17 | 154 |
| `_ST_GXW3_ETHER_NODE_INFO` | 2 | 8 |
| `_ST_GXW3_ETHER_REQ_IPADD_INFO` | 13 | 147 |
| `_ST_GXW3_ETHER_STATUS_DATA` | 6 | 38 |
| `_ST_GXW3_ETHER_STATUS_INFO` | 2 | 8 |
| `_ST_GXW3_FILELIST_LFNDUMW` | 9 | 298 |
| `_ST_GXW3_NETREF_CCIE_FIELD_CONFIG` | 13 | 98 |
| `_ST_GXW3_NETREF_CCIE_NEXUS_CONFIG` | 19 | 146 |
| `_ST_GXW3_NETREF_CCLINK_CONFIG` | 13 | 98 |
| `_ST_GXW3_TENSO_REF_CCIE_FIELD` | 4 | 30 |
| `_ST_GXW3_TENSO_REF_CCLINK` | 4 | 30 |
| `_ST_GXW3_TSNASLINKDATALIST_BASE` | 6 | 16 |
| `_ST_GXW3_TSNASLINKDATA_BASE` | 8 | 16 |
| `_ST_IQF_BASE_DETAIL` | 14 | 4986 |
| `_ST_IQF_CPUSLOTDETAIL` | 20 | 232 |
| `_ST_IQF_IOSLOTDETAIL` | 24 | 246 |
| `_ST_IQF_MOUNT_INFO` | 9 | 39920 |
| `_ST_IQF_POWERINFO` | 11 | 38 |
| `_ST_IQF_SYSMON_EXRAM` | 4 | 16 |
| `_ST_IQF_SYSMON_IEGATEWAY` | 2 | 4 |
| `_ST_IQF_SYSMON_IPADDRESS` | 4 | 28 |
| `_ST_IQR_BASE_DETAIL` | 14 | 4002 |
| `_ST_IQR_BASE_DETAIL_EX` | 15 | 4040 |
| `_ST_IQR_CPUSLOTDETAIL` | 20 | 232 |
| `_ST_IQR_IOSLOTDETAIL` | 24 | 246 |
| `_ST_IQR_MOUNT_INFO` | 9 | 32048 |
| `_ST_IQR_MOUNT_INFO_EX` | 9 | 32352 |
| `_ST_IQR_POWERINFO` | 11 | 38 |
| `_ST_IQR_SYSMON_EXRAM` | 4 | 16 |
| `_ST_IQR_SYSMON_IEGATEWAY` | 2 | 4 |
| `_ST_IQR_SYSMON_IPADDRESS` | 4 | 28 |
| `_ST_LABEL_ASSIGNMENT_DATA` | 4 | 16 |
| `_ST_LABEL_INFO` | 11 | 10704 |
| `_ST_M2G_BASE_DETAIL` | 17 | 4054 |
| `_ST_M2G_CPUSLOTDETAIL` | 21 | 236 |
| `_ST_M2G_IOSLOTDETAIL` | 24 | 246 |
| `_ST_M2G_MOUNT_INFO` | 9 | 32464 |
| `_ST_M2G_POWERINFO` | 12 | 40 |
| `_ST_M2G_SYSMON_EXRAM` | 4 | 16 |
| `_ST_M2G_SYSMON_IEGATEWAY` | 2 | 4 |
| `_ST_M2G_SYSMON_IPADDRESS` | 4 | 28 |
| `_ST_OBJID` | 11 | 48 |
| `_ST_OBJNAME` | 1 | 514 |
| `_ST_PLC_FILE` | 6 | 786 |
| `_ST_PLC_FILE_DATA` | 5 | 561 |
| `_ST_PROJECT_OBJECT` | 2 | 518 |
| `_ST_REFRESH_DEVICE_BASE` | 3 | 12 |
| `_ST_SLPRADIOBRIDGEMONDATA` | 5 | 140 |
| `_ST_SLPRADIOMONDATA` | 12 | 276 |
| `_ST_STATION_REFRESH_DEVICE` | 3 | 8 |
| `_ST_UNIT_DATA` | 8 | 214 |
| `_ST_UNIT_REFRESH_DEVICE` | 3 | 8 |
| `_ST_UPDATELIBPOU_ERROR` | 2 | 522 |
| `_ST_UPDATETIME` | 8 | 16 |
| `_ST_UPDATE_TIME` | 8 | 16 |
| `_ST_UPDATE_TIME_DATA` | 3 | 24 |
| `_stSystemBaseDetail` | 3 | 6 |
| `_stSystemBaseInfo` | 4 | 196 |
| `_stSystemConfigInfo` | 1 | 1568 |
| `_stSystemConfigInfoFXV` | 1 | 1280 |
| `_stSystemPowerInfo` | 2 | 4 |
| `_stSystemSlotInfo` | 7 | 14 |
| `_stSystemSlotInfoFXV` | 8 | 10 |

## 五、使用纪律

- **vtable 索引是接口内的绝对槽位**，前 7 个是 `QueryInterface`/`AddRef`/`Release`/`GetTypeInfoCount`/`GetTypeInfo`/`GetIDsOfNames`/`Invoke`。按索引直接调 `vtable[n]` 是可行的，但**换 GX Works3 版本后索引可能变**，必须重跑本页的生成逻辑核对。
- **`byte[32] lpbCallID` 是定长数组，不是指针**。后期绑定传不进去（`DISP_E_BADVARTYPE`），必须用 vtable + `create_string_buffer(..., 32)` 或 C# 的 `[MarshalAs(UnmanagedType.ByValArray, SizeConst=32)]`。
  - **已于 2026-11-27 实测成立**：32 位 Python + `ctypes.WINFUNCTYPE` 直接取 vtable 槽，`Project.OpenProject` → `Product.GetCulture` → `Project.CloseProject` 全通（`hr=0x0`，callid 由 DLL 写入非零值）。脚本见 `scripts/gxw3_open_probe32.py`，过程见 `open-interface.md`「已打通」一节与 `evidence-ledger.md` §十七。
  - **每个 coclass 必须先调自己的 `Initialize`**（`Project` 槽 7、`Product` 槽 7），漏调会直接在 DLL 内部崩 `0x0`。这一步不报错、返回 `hr=0`，所以极难发现。
- **结构体尺寸按 pack 1 手算，不信类型库声明**。原生侧按 pack 1 排布，且**部分方法写入远超声明尺寸**（上游实测 `GetDefaultConnection` 声明 504 字节、实际写 3.5 KB 以上，4.6 KB 缓冲区把宿主搞崩）。读结构体前先留足余量。
  - 已确认可按 pack 1 直接算的：`_ST_OBJNAME` = `ushort[257]` = **514 字节**（无填充，与声明一致）。
  - 已确认**声明不可信**的：`_ST_PLC_FILE_DATA` 声明 568 字节、实际步长 **561 字节**；`GetConnectionList` 每项 **1018 字节**。
- **数组输出的 `lpdwSize` 是元素个数，不是字节数**；数组由服务端分配，文档未说明归属。本包不主动释放（GX 进程随 `CloseProject` 退出）。
- **返回码 0 不证明成功**。有些调用返回非零也正常工作，有些返回 0 却什么都没做。**必须把结果读回来核对**。
- **已实测可用的只读方法**：`GetPlcTypeString`（槽 8，返回 CPU 型号）、`GetPOUNames`（槽 60，返回 `_ST_OBJNAME` 数组）、`GetPlcType`（槽 20，返回 series/type 两个 ulong）、`ExportUsedDeviceAndLabel`（槽 95，导出已用软元件清单）、`ExportProjectXml`（槽 24，导出 XML，**含梯形图指令表**）。`GetPOUNames` 的 `lPOUType` 在本机样本里 0/1/2/3/4 无差异，样本不足，不作结论。
- **`ExportUsedDeviceAndLabel` 的两个坑**：① 扩展名由调用方给、**内容由 GX 决定**——本机写 `.csv` 导出的却是 JSON（UTF-8 BOM，单行 `{"Records":[...]}`），解析前先嗅内容；② 记录里的 `AccessType` **1 = 只读引用、2 = 涉及写入**，是与"用法"而非"软元件类型"相关的标记（`X0` 在 `LD X0` 里是 1、在 `ADPRW ... X0 M0` 里是 2）。该结论由 14 条记录 + 对应指令自洽推出，**非厂商确认**，严格判断以指令表为准。
- **`ExportProjectXml`（槽 24）**：`bFormat` 上游只验证过 1。产物是 **UTF-16** XML，**但这是三菱方言不是标准 PLCopen**——正文用 `<instruction content="LD X0">`，标准 PLCopen 用 `contact`/`coil`/`block`，通用 PLCopen 工具读不了。梯形图在 `<bodyMLD>` 里，每条指令一个 `<instruction step="N" content="LD X0" />`。**未转换工程返回 0 但 bodyMLD 全空**（静默失败），判定成败必须数"有内容的 bodyMLD"而非看返回码；上游另记录过「0x1901 伴随有效文件」。解析三坑：`LD` 会被设备正则误读成 `L`+`D`（D 是十六进制数字）；`P0`/`P1` 是指针标号不是指令；注释行以 `;` 开头。
- **`GetPlcType` 的 `lpdwPlcType`/`lpdwPlcSeries` 在类型库里标 `[in]`，实际是输出**（第三方实测结论）。类型库方向标记不可全信。
- **编译/保存类方法（槽 13 `SaveProject`、40 `BuildProject`、41 `RebuildProject`、37 `IsProjectModified`、38 `IsProjectCompiled`）已实测可用**，但**必须只对副本用**。`OpenProject` 的 `pbIsReadOnly` 是 `[inout]`，置 0 才能编译；实测只在 `%TEMP%` 副本上置 0，原件 SHA-256 前后一致。三个计数（`lpdwError`/`lpdwWarning`/`lpdwCheckWarning`）才是内容，返回码不是结论。`IsProjectCompiled` 在已编译工程上前后都是 1，**不能**用"状态没变"推断"编译没生效"。
- **写能力是真实存在的，别写成"接口不支持"**：`DeviceWriteOpen`(88) / `DeviceWriteRun`(89) / `DeviceWriteClose`(90) 可批量写位/字/双字/四字软元件值；`Download`(142) 可把工程下发到 PLC；`SetConnectionList`(68) / `SetDefaultConnection`(22) 可改连接目标。**「不写值到真机」是代码选择，不是接口缺失**——护栏必须靠槽白名单，不能靠"没这个方法"。
- **`ReadDeviceRandom`(23) 只支持字设备**。位设备（`X`/`Y`/`M`/`SM`）返回 **`0x10000032`（设备指定矛盾）**，与"仿真没连上"是两回事，别混判。要读位状态得另找方法。
- **仿真启停要可写打开**：只读打开时 `StartSimulator`(29) 立即返回 `rc=0x1017`（0.0 秒）；可写打开才 `rc=0`，但**实测耗时 144.9 秒**。`StopSimulator`(30) 在没起来时返回 `rc=0x1020`。
- 本页只描述**接口形状**，不描述**行为**。任何方法能否成功、返回码含义、是否越界写，都不在本页范围内。
