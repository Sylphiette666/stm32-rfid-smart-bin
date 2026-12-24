package com.smartbin.control

import android.Manifest
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.viewModels
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Build
import androidx.compose.material.icons.filled.Dashboard
import androidx.compose.material.icons.filled.Gamepad
import androidx.compose.material.icons.filled.People
import androidx.compose.material.icons.filled.Sensors
import androidx.compose.material3.Icon
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.NavigationBarItemDefaults
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.sp
import androidx.core.content.ContextCompat
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.smartbin.control.protocol.OperatingMode
import com.smartbin.control.ui.components.InteractiveActionBanners
import com.smartbin.control.ui.components.TopSafetyHeader
import com.smartbin.control.ui.screens.BluetoothConnectSheet
import com.smartbin.control.ui.screens.DashboardScreen
import com.smartbin.control.ui.screens.DriveScreen
import com.smartbin.control.ui.screens.SensorsScreen
import com.smartbin.control.ui.screens.ToolsScreen
import com.smartbin.control.ui.screens.UsersScreen
import com.smartbin.control.ui.theme.CardBg
import com.smartbin.control.ui.theme.SmartBinTheme
import com.smartbin.control.ui.theme.SurfaceBg
import com.smartbin.control.ui.theme.TealContainer
import com.smartbin.control.ui.theme.TealPrimary
import com.smartbin.control.ui.theme.TextSecondary
import com.smartbin.control.viewmodel.SmartBinViewModel

class MainActivity : ComponentActivity() {

    private val viewModel: SmartBinViewModel by viewModels()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent {
            SmartBinTheme {
                SmartBinAppRoot(viewModel = viewModel)
            }
        }
    }
}

private data class NavTab(val label: String, val icon: ImageVector)

@Composable
private fun SmartBinAppRoot(viewModel: SmartBinViewModel) {
    val uiState by viewModel.uiState.collectAsStateWithLifecycle()
    val context = LocalContext.current
    val lifecycleOwner = LocalLifecycleOwner.current

    var selectedTab by remember { mutableIntStateOf(0) }
    var showConnectSheet by remember { mutableStateOf(false) }

    val requiredPermissions = remember {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            arrayOf(
                Manifest.permission.BLUETOOTH_CONNECT,
                Manifest.permission.BLUETOOTH_SCAN
            )
        } else {
            arrayOf(
                Manifest.permission.BLUETOOTH,
                Manifest.permission.BLUETOOTH_ADMIN,
                Manifest.permission.ACCESS_FINE_LOCATION
            )
        }
    }

    fun checkPermissions(): Boolean = requiredPermissions.all {
        ContextCompat.checkSelfPermission(context, it) == PackageManager.PERMISSION_GRANTED
    }

    var hasBtPermissions by remember { mutableStateOf(checkPermissions()) }

    val permissionLauncher = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.RequestMultiplePermissions()
    ) {
        hasBtPermissions = checkPermissions()
        if (hasBtPermissions) {
            viewModel.refreshPairedDevices()
        }
    }

    // Critical safety guard: stop active remote driving immediately when app leaves foreground
    DisposableEffect(lifecycleOwner) {
        val observer = LifecycleEventObserver { _, event ->
            if (event == Lifecycle.Event.ON_PAUSE || event == Lifecycle.Event.ON_STOP) {
                viewModel.onAppBackgrounded()
            }
        }
        lifecycleOwner.lifecycle.addObserver(observer)
        onDispose { lifecycleOwner.lifecycle.removeObserver(observer) }
    }

    val tabs = remember {
        listOf(
            NavTab("模型", Icons.Default.Dashboard),
            NavTab("遥控", Icons.Default.Gamepad),
            NavTab("账户", Icons.Default.People),
            NavTab("传感", Icons.Default.Sensors),
            NavTab("工具", Icons.Default.Build)
        )
    }

    Scaffold(
        containerColor = SurfaceBg,
        topBar = {
            Column(
                modifier = Modifier
                    .background(CardBg)
                    .statusBarsPadding()
            ) {
                TopSafetyHeader(
                    uiState = uiState,
                    onOpenConnectSheet = {
                        hasBtPermissions = checkPermissions()
                        if (hasBtPermissions) viewModel.refreshPairedDevices()
                        showConnectSheet = true
                    },
                    onEmergencyStop = viewModel::emergencyStop
                )
            }
        },
        bottomBar = {
            NavigationBar(containerColor = CardBg) {
                tabs.forEachIndexed { idx, tab ->
                    NavigationBarItem(
                        selected = selectedTab == idx,
                        onClick = {
                            if (selectedTab == 1 && idx != 1) {
                                viewModel.stopDriving(sendStopCommand = true)
                            }
                            selectedTab = idx
                        },
                        icon = { Icon(tab.icon, contentDescription = tab.label) },
                        label = { Text(tab.label, fontSize = 11.5.sp) },
                        colors = NavigationBarItemDefaults.colors(
                            selectedIconColor = TealPrimary,
                            selectedTextColor = TealPrimary,
                            indicatorColor = TealContainer,
                            unselectedIconColor = TextSecondary,
                            unselectedTextColor = TextSecondary
                        )
                    )
                }
            }
        }
    ) { innerPadding ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(innerPadding)
        ) {
            InteractiveActionBanners(
                uiState = uiState,
                onConfirm = viewModel::confirmPending,
                onCancel = viewModel::cancelPending,
                onDismissMessage = viewModel::dismissBanner
            )

            Box(modifier = Modifier.weight(1f)) {
                when (selectedTab) {
                    0 -> DashboardScreen(
                        uiState = uiState,
                        onRefresh = viewModel::refreshNow,
                        onArm = viewModel::armActuators,
                        onDisarm = viewModel::disarmActuators,
                        onClearFaults = viewModel::clearFaults,
                        onEmergencyStop = viewModel::emergencyStop,
                        onSwitchMode = viewModel::switchMode,
                        onOpenLid = viewModel::openLid,
                        onCloseLid = viewModel::closeLid,
                        onSetLightMode = viewModel::setLightMode,
                        onSetSensorEnabled = viewModel::setSensorEnabled,
                        onSetVolume = viewModel::setVolume,
                        onSetMute = viewModel::setMute,
                        onTestBeep = viewModel::testBeep,
                        onNavigateToTab = { tabIdx -> selectedTab = tabIdx }
                    )

                    1 -> DriveScreen(
                        uiState = uiState,
                        onPrepareManualDrive = viewModel::prepareForManualDrive,
                        onSwitchToManual = { viewModel.switchMode(OperatingMode.MANUAL) },
                        onArm = viewModel::armActuators,
                        onClearFaults = viewModel::clearFaults,
                        onSpeedChange = viewModel::setDriveSpeedPercent,
                        onStartDrive = viewModel::startDriving,
                        onStopDrive = { viewModel.stopDriving(sendStopCommand = true) },
                        onEmergencyStop = viewModel::emergencyStop,
                        onStartLineStation = viewModel::startLineFollowing,
                        onSetMaxPwm = { pwm -> viewModel.sendSetConfig("PWM", pwm) }
                    )

                    2 -> UsersScreen(
                        uiState = uiState,
                        onRefreshUsers = viewModel::requestUsersList,
                        onQueryUser = viewModel::queryUserById,
                        onSelectUser = viewModel::selectUser,
                        onRegisterUser = viewModel::startRegisterUser,
                        onAdminRecover = viewModel::startAdminRecover,
                        onChangeStatus = viewModel::changeUserStatus,
                        onChangeRole = viewModel::changeUserRole,
                        onRedeem = viewModel::redeemPoints,
                        onExportAll = viewModel::requestFullExport,
                        onCancelExport = viewModel::cancelPending,
                        onShareCsv = { viewModel.shareExportedCsv(context) }
                    )

                    3 -> SensorsScreen(
                        uiState = uiState,
                        onRefreshNow = viewModel::refreshNow
                    )

                    else -> ToolsScreen(
                        uiState = uiState,
                        onSendSetConfig = viewModel::sendSetConfig,
                        onSendServoPulse = viewModel::sendServoPulse,
                        onDisarm = viewModel::disarmActuators,
                        onCardBlockTest = viewModel::startCardBlockTest,
                        onSendCustomCommand = viewModel::sendCustomCommand,
                        onSetAutoPolling = viewModel::setAutoPolling,
                        onSetShowPoll = viewModel::setShowPollInTerminal,
                        onClearTerminal = viewModel::clearTerminal,
                        onDemoSwipeCard = viewModel::demoSwipeCard,
                        onDemoDepositDrop = viewModel::demoDepositDrop,
                        onDemoToggleFault = viewModel::demoToggleFault
                    )
                }
            }
        }
    }

    if (showConnectSheet) {
        BluetoothConnectSheet(
            uiState = uiState,
            hasBluetoothPermissions = hasBtPermissions,
            onRequestPermissions = { permissionLauncher.launch(requiredPermissions) },
            onRefreshPaired = viewModel::refreshPairedDevices,
            onStartScan = viewModel::startBluetoothScan,
            onStopScan = viewModel::stopBluetoothScan,
            onConnectDevice = viewModel::connectToBluetoothDevice,
            onStartDemo = viewModel::connectDemoMode,
            onDisconnect = viewModel::disconnect,
            onDismiss = {
                viewModel.stopBluetoothScan()
                showConnectSheet = false
            }
        )
    }
}
