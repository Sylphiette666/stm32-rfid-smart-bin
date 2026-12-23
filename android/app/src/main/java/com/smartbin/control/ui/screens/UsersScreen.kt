package com.smartbin.control.ui.screens

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.CardGiftcard
import androidx.compose.material.icons.filled.Contactless
import androidx.compose.material.icons.filled.Download
import androidx.compose.material.icons.filled.EmojiEvents
import androidx.compose.material.icons.filled.History
import androidx.compose.material.icons.filled.PersonAdd
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.Share
import androidx.compose.material.icons.filled.Shield
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.SegmentedButton
import androidx.compose.material3.SegmentedButtonDefaults
import androidx.compose.material3.SingleChoiceSegmentedButtonRow
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.smartbin.control.protocol.SmartBinUser
import com.smartbin.control.protocol.TxType
import com.smartbin.control.protocol.UserRole
import com.smartbin.control.protocol.UserStatus
import com.smartbin.control.ui.components.SectionCard
import com.smartbin.control.ui.components.StatusPill
import com.smartbin.control.ui.theme.BorderSubtle
import com.smartbin.control.ui.theme.DangerRed
import com.smartbin.control.ui.theme.DangerRedContainer
import com.smartbin.control.ui.theme.InfoBlue
import com.smartbin.control.ui.theme.InfoBlueContainer
import com.smartbin.control.ui.theme.SuccessGreen
import com.smartbin.control.ui.theme.SuccessGreenContainer
import com.smartbin.control.ui.theme.TealContainer
import com.smartbin.control.ui.theme.TealPrimary
import com.smartbin.control.ui.theme.TextPrimary
import com.smartbin.control.ui.theme.TextSecondary
import com.smartbin.control.ui.theme.WarningAmber
import com.smartbin.control.ui.theme.WarningAmberContainer
import com.smartbin.control.viewmodel.CsvSyncMode
import com.smartbin.control.viewmodel.SmartBinUiState

@Composable
fun UsersScreen(
    uiState: SmartBinUiState,
    onRefreshUsers: () -> Unit,
    onQueryUser: (Int) -> Unit,
    onSelectUser: (Int) -> Unit,
    onRegisterUser: () -> Unit,
    onAdminRecover: () -> Unit,
    onChangeStatus: (Int, String) -> Unit,
    onChangeRole: (Int, UserRole) -> Unit,
    onRedeem: (Int) -> Unit,
    onExportAll: () -> Unit,
    onCancelExport: () -> Unit,
    onShareCsv: () -> Unit
) {
    var subTab by remember { mutableIntStateOf(0) }
    var queryIdInput by remember { mutableStateOf("1") }
    var logFilter by remember { mutableStateOf<TxType?>(null) }
    val enabled = uiState.isConnected
    val syncing = uiState.csvSyncMode != CsvSyncMode.NONE
    val context = LocalContext.current

    Column(modifier = Modifier.fillMaxSize()) {
        // Sub-tab segmented switcher
        SingleChoiceSegmentedButtonRow(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 12.dp, vertical = 8.dp)
        ) {
            listOf("账户管理", "积分排行", "日志导出").forEachIndexed { idx, label ->
                SegmentedButton(
                    selected = subTab == idx,
                    onClick = { subTab = idx },
                    shape = SegmentedButtonDefaults.itemShape(index = idx, count = 3)
                ) {
                    Text(label, fontSize = 13.sp, fontWeight = FontWeight.SemiBold)
                }
            }
        }

        when (subTab) {
            0 -> AccountsSubTab(
                uiState = uiState,
                enabled = enabled,
                syncing = syncing,
                queryIdInput = queryIdInput,
                onQueryIdChange = { queryIdInput = it.filter { c -> c.isDigit() }.take(2) },
                onQueryUser = { queryIdInput.toIntOrNull()?.let(onQueryUser) },
                onRefreshUsers = onRefreshUsers,
                onSelectUser = onSelectUser,
                onRegisterUser = onRegisterUser,
                onAdminRecover = onAdminRecover,
                onChangeStatus = onChangeStatus,
                onChangeRole = onChangeRole,
                onRedeem = onRedeem
            )

            1 -> LeaderboardSubTab(
                uiState = uiState,
                enabled = enabled,
                syncing = syncing,
                onRefreshUsers = onRefreshUsers
            )

            else -> LogsExportSubTab(
                uiState = uiState,
                enabled = enabled,
                syncing = syncing,
                logFilter = logFilter,
                onFilterChange = { logFilter = it },
                onExportAll = onExportAll,
                onCancelExport = onCancelExport,
                onShareCsv = {
                    val _unused = context
                    onShareCsv()
                }
            )
        }
    }
}

@Composable
private fun AccountsSubTab(
    uiState: SmartBinUiState,
    enabled: Boolean,
    syncing: Boolean,
    queryIdInput: String,
    onQueryIdChange: (String) -> Unit,
    onQueryUser: () -> Unit,
    onRefreshUsers: () -> Unit,
    onSelectUser: (Int) -> Unit,
    onRegisterUser: () -> Unit,
    onAdminRecover: () -> Unit,
    onChangeStatus: (Int, String) -> Unit,
    onChangeRole: (Int, UserRole) -> Unit,
    onRedeem: (Int) -> Unit
) {
    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(horizontal = 12.dp, vertical = 6.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp)
    ) {
        // Real-time last card swipe
        item {
            SectionCard(
                title = "实时 RFID 刷卡状态",
                icon = Icons.Default.Contactless,
                trailing = {
                    StatusPill(
                        text = if (uiState.config.isAdminActive) {
                            "管理员授权 ${uiState.config.adminSecondsLeft}s"
                        } else {
                            "未授权管理员"
                        },
                        containerColor = if (uiState.config.isAdminActive) SuccessGreenContainer else Color(0xFFE2E8F0),
                        contentColor = if (uiState.config.isAdminActive) SuccessGreen else TextSecondary
                    )
                }
            ) {
                val card = uiState.lastCardEvent
                if (card == null) {
                    Text(
                        text = "等待刷卡推送（在 RC522 读卡区贴卡后，此处自动实时显示完整 UID 与积分余额）",
                        fontSize = 12.5.sp,
                        color = TextSecondary
                    )
                } else {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Column {
                            Text(
                                text = "UID: ${card.uid}",
                                fontFamily = FontFamily.Monospace,
                                fontWeight = FontWeight.Bold,
                                fontSize = 15.sp,
                                color = TealPrimary
                            )
                            Text(
                                text = if (card.userId != null) {
                                    "用户 #${card.userId} · 积分 ${card.points} · 投放 ${card.count} 次 · ${card.status?.label ?: ""}"
                                } else {
                                    "未注册卡片或等待账户匹配"
                                },
                                fontSize = 12.5.sp,
                                color = TextPrimary
                            )
                        }
                    }
                }
            }
        }

        // Quick Actions: Register, Redeem, Query by ID
        item {
            SectionCard(title = "快捷办理：注册 / 兑换 / 按号查询", icon = Icons.Default.CardGiftcard) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    Button(
                        onClick = onRegisterUser,
                        enabled = enabled,
                        colors = ButtonDefaults.buttonColors(containerColor = TealPrimary),
                        shape = RoundedCornerShape(10.dp),
                        modifier = Modifier.weight(1f)
                    ) {
                        Icon(Icons.Default.PersonAdd, null, modifier = Modifier.size(16.dp))
                        Spacer(Modifier.width(4.dp))
                        Text("注册新卡", fontSize = 13.sp)
                    }
                    OutlinedButton(
                        onClick = onAdminRecover,
                        enabled = enabled,
                        shape = RoundedCornerShape(10.dp),
                        modifier = Modifier.weight(1f)
                    ) {
                        Icon(Icons.Default.Shield, null, modifier = Modifier.size(16.dp))
                        Spacer(Modifier.width(4.dp))
                        Text("管理员恢复", fontSize = 13.sp)
                    }
                }

                Spacer(Modifier.height(8.dp))

                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    Button(
                        onClick = { onRedeem(5) },
                        enabled = enabled,
                        colors = ButtonDefaults.buttonColors(containerColor = WarningAmber),
                        shape = RoundedCornerShape(10.dp),
                        modifier = Modifier.weight(1f)
                    ) {
                        Text("积分兑换 -5 分", fontSize = 13.sp, fontWeight = FontWeight.Bold)
                    }
                    Button(
                        onClick = { onRedeem(10) },
                        enabled = enabled,
                        colors = ButtonDefaults.buttonColors(containerColor = Color(0xFFB45309)),
                        shape = RoundedCornerShape(10.dp),
                        modifier = Modifier.weight(1f)
                    ) {
                        Text("积分兑换 -10 分", fontSize = 13.sp, fontWeight = FontWeight.Bold)
                    }
                }
                Spacer(Modifier.height(4.dp))
                Text(
                    text = "兑换步骤：切至「查询模式」→ 刷该用户卡 → 点击上方兑换 → 在顶部确认条点击「确认提交」。",
                    fontSize = 11.sp,
                    color = TextSecondary
                )

                Spacer(Modifier.height(10.dp))

                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    OutlinedTextField(
                        value = queryIdInput,
                        onValueChange = onQueryIdChange,
                        label = { Text("用户编号 (1~64)", fontSize = 12.sp) },
                        singleLine = true,
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
                        modifier = Modifier.weight(1f)
                    )
                    Button(
                        onClick = onQueryUser,
                        enabled = enabled && queryIdInput.isNotEmpty(),
                        shape = RoundedCornerShape(10.dp)
                    ) {
                        Icon(Icons.Default.Search, null, modifier = Modifier.size(16.dp))
                        Spacer(Modifier.width(3.dp))
                        Text("查询")
                    }
                }

                uiState.lastQueriedUser?.let { uq ->
                    Spacer(Modifier.height(6.dp))
                    Text(
                        text = "最近查询：用户 #${uq.id}｜积分 ${uq.points}｜投放 ${uq.count} 次｜${uq.status.label}",
                        fontSize = 12.sp,
                        color = InfoBlue,
                        fontWeight = FontWeight.SemiBold
                    )
                }
            }
        }

        // Registered Users List Header
        item {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = 4.dp),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text(
                    text = "已注册账户列表（${uiState.users.size} / 64）",
                    fontWeight = FontWeight.Bold,
                    fontSize = 15.sp,
                    color = TextPrimary
                )
                OutlinedButton(
                    onClick = onRefreshUsers,
                    enabled = enabled && !syncing,
                    contentPadding = PaddingValues(horizontal = 10.dp, vertical = 4.dp)
                ) {
                    if (syncing && uiState.csvSyncMode == CsvSyncMode.USERS_ONLY) {
                        CircularProgressIndicator(modifier = Modifier.size(14.dp), strokeWidth = 2.dp)
                    } else {
                        Icon(Icons.Default.Refresh, null, modifier = Modifier.size(15.dp))
                    }
                    Spacer(Modifier.width(4.dp))
                    Text("刷新列表", fontSize = 12.sp)
                }
            }
        }

        if (uiState.users.isEmpty()) {
            item {
                Surface(
                    shape = RoundedCornerShape(12.dp),
                    color = Color.White,
                    border = BorderStroke(1.dp, BorderSubtle),
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Text(
                        text = "尚未加载用户列表。连接设备后点击右上角「刷新列表」即可通过 USERS 指令秒刷全部账户。",
                        fontSize = 13.sp,
                        color = TextSecondary,
                        modifier = Modifier.padding(16.dp)
                    )
                }
            }
        } else {
            items(uiState.users, key = { it.id }) { user ->
                UserItemCard(
                    user = user,
                    isSelected = uiState.config.selectedUserId == user.id,
                    enabled = enabled,
                    onSelect = { onSelectUser(user.id) },
                    onChangeStatus = { cmd -> onChangeStatus(user.id, cmd) },
                    onToggleRole = {
                        val nextRole = if (user.role == UserRole.ADMIN) UserRole.USER else UserRole.ADMIN
                        onChangeRole(user.id, nextRole)
                    }
                )
            }
        }

        item { Spacer(Modifier.height(12.dp)) }
    }
}

@Composable
private fun UserItemCard(
    user: SmartBinUser,
    isSelected: Boolean,
    enabled: Boolean,
    onSelect: () -> Unit,
    onChangeStatus: (String) -> Unit,
    onToggleRole: () -> Unit
) {
    Surface(
        shape = RoundedCornerShape(14.dp),
        color = if (isSelected) TealContainer.copy(alpha = 0.28f) else Color.White,
        border = BorderStroke(if (isSelected) 1.5.dp else 1.dp, if (isSelected) TealPrimary else BorderSubtle),
        modifier = Modifier.fillMaxWidth()
    ) {
        Column(modifier = Modifier.padding(12.dp)) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    Text(
                        text = "用户 #${user.id}",
                        fontWeight = FontWeight.Bold,
                        fontSize = 15.sp,
                        color = TextPrimary
                    )
                    StatusPill(
                        text = user.role.label,
                        containerColor = if (user.role == UserRole.ADMIN) WarningAmberContainer else InfoBlueContainer,
                        contentColor = if (user.role == UserRole.ADMIN) WarningAmber else InfoBlue
                    )
                    val (stBg, stFg) = when (user.status) {
                        UserStatus.ACTIVE -> SuccessGreenContainer to SuccessGreen
                        UserStatus.LOST -> WarningAmberContainer to WarningAmber
                        UserStatus.DELETED -> DangerRedContainer to DangerRed
                    }
                    StatusPill(user.status.label, stBg, stFg)
                }
                Text(
                    text = "${user.points} 分",
                    fontWeight = FontWeight.ExtraBold,
                    fontSize = 17.sp,
                    color = TealPrimary
                )
            }
            Spacer(Modifier.height(4.dp))
            Text(
                text = "UID: ${user.uid}   ·   累计投放 ${user.count} 次",
                fontFamily = FontFamily.Monospace,
                fontSize = 12.sp,
                color = TextSecondary
            )
            Spacer(Modifier.height(8.dp))
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(6.dp)
            ) {
                MiniActionBtn("选中", enabled, onSelect, Modifier.weight(1f))
                if (user.status == UserStatus.ACTIVE) {
                    MiniActionBtn("挂失", enabled, { onChangeStatus("LOST") }, Modifier.weight(1f))
                    MiniActionBtn("注销", enabled, { onChangeStatus("DELETE") }, Modifier.weight(1f), danger = true)
                } else {
                    MiniActionBtn("恢复正常", enabled, { onChangeStatus("RESTORE") }, Modifier.weight(2f))
                }
                MiniActionBtn(
                    if (user.role == UserRole.ADMIN) "降普通" else "升管理",
                    enabled,
                    onToggleRole,
                    Modifier.weight(1.1f)
                )
            }
        }
    }
}

@Composable
private fun MiniActionBtn(
    label: String,
    enabled: Boolean,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
    danger: Boolean = false
) {
    OutlinedButton(
        onClick = onClick,
        enabled = enabled,
        modifier = modifier.height(34.dp),
        shape = RoundedCornerShape(8.dp),
        border = BorderStroke(1.dp, if (danger) DangerRed.copy(alpha = 0.6f) else BorderSubtle),
        contentPadding = PaddingValues(horizontal = 4.dp, vertical = 0.dp)
    ) {
        Text(
            text = label,
            fontSize = 11.5.sp,
            color = if (danger) DangerRed else TextPrimary,
            maxLines = 1
        )
    }
}

@Composable
private fun LeaderboardSubTab(
    uiState: SmartBinUiState,
    enabled: Boolean,
    syncing: Boolean,
    onRefreshUsers: () -> Unit
) {
    val ranked = uiState.leaderboard
    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(12.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp)
    ) {
        item {
            SectionCard(
                title = "环保积分排行榜",
                icon = Icons.Default.EmojiEvents,
                trailing = {
                    OutlinedButton(
                        onClick = onRefreshUsers,
                        enabled = enabled && !syncing,
                        contentPadding = PaddingValues(horizontal = 10.dp, vertical = 2.dp)
                    ) {
                        Text("刷新排名", fontSize = 12.sp)
                    }
                }
            ) {
                Text(
                    text = "规则与本机 OLED 排行榜完全一致：仅统计「有效普通用户」，按积分降序、同分按编号升序排列。",
                    fontSize = 12.sp,
                    color = TextSecondary
                )
            }
        }

        if (ranked.isEmpty()) {
            item {
                Surface(
                    shape = RoundedCornerShape(14.dp),
                    color = Color.White,
                    border = BorderStroke(1.dp, BorderSubtle),
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Text(
                        text = "暂无有效普通用户积分数据，点击「刷新排名」获取最新账本。",
                        fontSize = 13.sp,
                        color = TextSecondary,
                        modifier = Modifier.padding(16.dp)
                    )
                }
            }
        } else {
            itemsIndexed(ranked, key = { _, u -> u.id }) { index, user ->
                val rank = index + 1
                val medalColor = when (rank) {
                    1 -> Color(0xFFD97706)
                    2 -> Color(0xFF64748B)
                    3 -> Color(0xFFB45309)
                    else -> TealPrimary
                }
                Surface(
                    shape = RoundedCornerShape(14.dp),
                    color = if (rank <= 3) WarningAmberContainer.copy(alpha = 0.22f) else Color.White,
                    border = BorderStroke(1.dp, if (rank == 1) WarningAmber else BorderSubtle),
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Row(
                        modifier = Modifier.padding(14.dp),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        StatusPill(
                            text = "#$rank",
                            containerColor = medalColor.copy(alpha = 0.16f),
                            contentColor = medalColor
                        )
                        Spacer(Modifier.width(12.dp))
                        Column(modifier = Modifier.weight(1f)) {
                            Text(
                                text = "用户 #${user.id}",
                                fontWeight = FontWeight.Bold,
                                fontSize = 15.sp,
                                color = TextPrimary
                            )
                            Text(
                                text = "UID: ${user.uid} · 投放 ${user.count} 次",
                                fontSize = 12.sp,
                                color = TextSecondary
                            )
                        }
                        Text(
                            text = "${user.points} 分",
                            fontWeight = FontWeight.ExtraBold,
                            fontSize = 20.sp,
                            color = medalColor
                        )
                    }
                }
            }
        }
    }
}

@Composable
private fun LogsExportSubTab(
    uiState: SmartBinUiState,
    enabled: Boolean,
    syncing: Boolean,
    logFilter: TxType?,
    onFilterChange: (TxType?) -> Unit,
    onExportAll: () -> Unit,
    onCancelExport: () -> Unit,
    onShareCsv: () -> Unit
) {
    val filteredLogs = remember(uiState.logs, logFilter) {
        if (logFilter == null) uiState.logs else uiState.logs.filter { it.type == logFilter }
    }

    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(12.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp)
    ) {
        item {
            SectionCard(title = "NOR Flash 全量账本与 CSV 导出", icon = Icons.Default.History) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    if (syncing && uiState.csvSyncMode == CsvSyncMode.FULL_EXPORT) {
                        Button(
                            onClick = onCancelExport,
                            colors = ButtonDefaults.buttonColors(containerColor = DangerRed),
                            shape = RoundedCornerShape(10.dp),
                            modifier = Modifier.weight(1f)
                        ) {
                            CircularProgressIndicator(
                                color = Color.White,
                                strokeWidth = 2.dp,
                                modifier = Modifier.size(15.dp)
                            )
                            Spacer(Modifier.width(6.dp))
                            Text("已收 ${uiState.csvLinesReceived} 行 · 取消")
                        }
                    } else {
                        Button(
                            onClick = onExportAll,
                            enabled = enabled && !syncing,
                            colors = ButtonDefaults.buttonColors(containerColor = TealPrimary),
                            shape = RoundedCornerShape(10.dp),
                            modifier = Modifier.weight(1f)
                        ) {
                            Icon(Icons.Default.Download, null, modifier = Modifier.size(16.dp))
                            Spacer(Modifier.width(4.dp))
                            Text("蓝牙全量导出 EXPORT", fontSize = 13.sp)
                        }
                    }

                    OutlinedButton(
                        onClick = onShareCsv,
                        enabled = uiState.lastExportCsvText.isNotBlank(),
                        shape = RoundedCornerShape(10.dp)
                    ) {
                        Icon(Icons.Default.Share, null, modifier = Modifier.size(16.dp))
                        Spacer(Modifier.width(4.dp))
                        Text("分享 CSV")
                    }
                }

                Spacer(Modifier.height(8.dp))

                // Filter chips
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(6.dp)
                ) {
                    listOf(
                        null to "全部",
                        TxType.DEPOSIT to "投放",
                        TxType.REDEEM to "兑换",
                        TxType.REGISTER to "注册",
                        TxType.CONFIG to "配置"
                    ).forEach { (type, title) ->
                        FilterChip(
                            selected = logFilter == type,
                            onClick = { onFilterChange(type) },
                            label = { Text(title, fontSize = 11.5.sp) }
                        )
                    }
                }
            }
        }

        if (filteredLogs.isEmpty()) {
            item {
                Surface(
                    shape = RoundedCornerShape(12.dp),
                    color = Color.White,
                    border = BorderStroke(1.dp, BorderSubtle),
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Text(
                        text = if (uiState.logs.isEmpty()) {
                            "尚未导出历史交易日志。保持设备静止空闲后点击上方「蓝牙全量导出 EXPORT」。"
                        } else {
                            "当前筛选条件下无记录。"
                        },
                        fontSize = 13.sp,
                        color = TextSecondary,
                        modifier = Modifier.padding(16.dp)
                    )
                }
            }
        } else {
            items(filteredLogs, key = { it.seq }) { log ->
                Surface(
                    shape = RoundedCornerShape(12.dp),
                    color = Color.White,
                    border = BorderStroke(1.dp, BorderSubtle),
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Row(
                        modifier = Modifier.padding(12.dp),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Column(modifier = Modifier.weight(1f)) {
                            Row(
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(6.dp)
                            ) {
                                Text(
                                    text = "SEQ #${log.seq}",
                                    fontWeight = FontWeight.Bold,
                                    fontSize = 13.5.sp,
                                    color = TextPrimary
                                )
                                StatusPill(
                                    text = log.type?.label ?: "类型${log.typeCode}",
                                    containerColor = TealContainer,
                                    contentColor = TealPrimary
                                )
                            }
                            Spacer(Modifier.height(3.dp))
                            Text(
                                text = if (log.isConfig) {
                                    "系统参数持久化配置更新"
                                } else {
                                    "用户 #${log.userId} · 余额 ${log.pointsAfter} · 累计 ${log.countAfter} 次 · 启动#${log.bootId}"
                                },
                                fontSize = 11.5.sp,
                                color = TextSecondary
                            )
                        }
                        if (!log.isConfig && log.delta != 0L) {
                            Text(
                                text = if (log.delta > 0) "+${log.delta}" else "${log.delta}",
                                fontWeight = FontWeight.ExtraBold,
                                fontSize = 16.sp,
                                color = if (log.delta > 0) SuccessGreen else WarningAmber
                            )
                        }
                    }
                }
            }
        }
    }
}
