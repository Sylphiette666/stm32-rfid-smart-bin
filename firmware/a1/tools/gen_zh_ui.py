#!/usr/bin/env python3
"""Generate pure-ASCII C headers for 16x16 Chinese + 8x16 ASCII OLED UI.

Uses macOS's hand-tuned 16x16 GB18030 pixel bitmap font (NISC18030.ttf) for CJK
and Monaco (13px / 12px fallback for 8px-wide chars) for crisp 8x16 ASCII with a
guaranteed 1-pixel inter-character gap.

All generated .h files are strictly 7-bit ASCII so GCC, Clang, ArmClang/Keil and
MSVC (regardless of Windows codepage) compile identical UTF-8 byte sequences.
"""
from pathlib import Path
import sys

from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
NISC_FONT = Path("/System/Library/Fonts/Supplemental/NISC18030.ttf")
MONACO_FONT = Path("/System/Library/Fonts/Monaco.ttf")

# Control prefixes interpreted by display_panel() in src/devices.c:
#   \x01 : inverted centered title bar (white background, black text)
#   \x02 : centered normal text
#   \x03 : full-screen giant text (64x64 for 2 chars, 32x32 for 2 rows)
HDR = "\x01"
CTR = "\x02"
BIG = "\x03"

# All Chinese UI strings used across the firmware.
# Values with format specifiers (%u, %s, %ld, %d) are width-checked with worst-case samples.
STRINGS = {
    # Boot splash (rendered at 2x 32x32 in display_splash)
    "ZH_SPLASH_TOP": ("智能", "Smart"),
    "ZH_SPLASH_BOT": ("垃圾桶", "Bin"),
    "ZH_OWNER_NAME": ("王海睿", "Owner name"),

    # Full-screen 1-second activity popups (64x64 for 2 chars, 32x32x2 rows for 4 chars)
    "ZH_FS_OPEN": (BIG + "开盖", "Fullscreen: open lid"),
    "ZH_FS_CLOSE": (BIG + "闭盖", "Fullscreen: close lid"),
    "ZH_FS_LIGHT": (BIG + "照明", "Fullscreen: lighting on"),
    "ZH_FS_ESTOP": (BIG + "急停", "Fullscreen: emergency stop"),
    "ZH_FS_TRASH_TOP": (BIG + "垃圾", "Fullscreen: trash top"),
    "ZH_FS_TRASH_BOT": (BIG + "入桶", "Fullscreen: trash bottom"),

    # Mode names (4 chars = 64px)
    "ZH_MODE_DEPOSIT": ("投放模式", "Deposit mode"),
    "ZH_MODE_QUERY": ("查询模式", "Query mode"),
    "ZH_MODE_MANUAL": ("遥控模式", "Manual mode"),
    "ZH_MODE_LINE": ("自动循迹", "Line mode"),
    "ZH_MODE_CONVENIENCE": ("便捷开盖", "Convenience mode"),
    "ZH_MODE_MAINTENANCE": ("维护模式", "Maintenance mode"),

    # Menu items (25 entries, max 7 chars = 112px with "> " prefix <= 128px)
    "ZH_MENU_0": ("投放模式", "Menu 0: deposit"),
    "ZH_MENU_1": ("查询模式", "Menu 1: query"),
    "ZH_MENU_2": ("遥控模式", "Menu 2: manual"),
    "ZH_MENU_3": ("循迹至站点1", "Menu 3: line station 1"),
    "ZH_MENU_4": ("循迹至站点2", "Menu 4: line station 2"),
    "ZH_MENU_5": ("便捷开盖模式", "Menu 5: convenience"),
    "ZH_MENU_6": ("最近投放记录", "Menu 6: recent records"),
    "ZH_MENU_7": ("用户积分排行", "Menu 7: ranking"),
    "ZH_MENU_8": ("注册新用户卡", "Menu 8: register"),
    "ZH_MENU_9": ("挂失当前用户", "Menu 9: mark lost"),
    "ZH_MENU_10": ("注销当前用户", "Menu 10: delete user"),
    "ZH_MENU_11": ("积分兑换5分", "Menu 11: redeem 5"),
    "ZH_MENU_12": ("积分兑换10分", "Menu 12: redeem 10"),
    "ZH_MENU_13": ("维护清桶模式", "Menu 13: maintenance"),
    "ZH_MENU_14": ("读取测试卡块4", "Menu 14: card read 4"),
    "ZH_MENU_15": ("写入测试卡块4", "Menu 15: card write 4"),
    "ZH_MENU_16": ("清除系统故障", "Menu 16: clear fault"),
    "ZH_MENU_17": ("手动关闭桶盖", "Menu 17: close lid"),
    "ZH_MENU_18": ("切换语音静音", "Menu 18: mute toggle"),
    "ZH_MENU_19": ("解锁执行机构", "Menu 19: arm outputs"),
    "ZH_MENU_20": ("锁定执行机构", "Menu 20: disarm outputs"),
    "ZH_MENU_21": ("环境与姿态页", "Menu 21: environment"),
    "ZH_MENU_22": ("调节语音音量", "Menu 22: volume"),
    "ZH_MENU_23": ("手动开盖取物", "Menu 23: manual open retrieve"),
    "ZH_MENU_24": ("手动开关照明", "Menu 24: manual light toggle"),
    "ZH_MENU_25": ("手动循迹调试", "Menu 25: offline manual line follow"),

    # Fault names (2 chars each = 32px)
    "ZH_FLT_ESTOP": ("急停", "Fault: E-stop"),
    "ZH_FLT_COLLISION": ("碰撞", "Fault: collision"),
    "ZH_FLT_TILT": ("倾倒", "Fault: tilt"),
    "ZH_FLT_BATTERY": ("低电", "Fault: battery"),
    "ZH_FLT_LID": ("桶盖", "Fault: lid"),
    "ZH_FLT_MCP": ("扩展", "Fault: MCP"),
    "ZH_FLT_MPU": ("姿态", "Fault: MPU"),
    "ZH_FLT_OBSTACLE": ("障碍", "Fault: obstacle"),
    "ZH_FLT_LINE": ("脱线", "Fault: line lost"),
    "ZH_FLT_STOP": ("停机", "Fault: stop latch"),
    "ZH_FLT_COMMAND": ("超时", "Fault: command timeout"),
    "ZH_FLT_CLOCK": ("时钟", "Fault: clock"),
    "ZH_FLT_SCHED": ("调度", "Fault: scheduler"),
    "ZH_FLT_ADC": ("采样", "Fault: ADC"),

    # Transaction type names (2 chars each)
    "ZH_TX_REGISTER": ("注册", "Tx register"),
    "ZH_TX_STATUS": ("状态", "Tx status"),
    "ZH_TX_DEPOSIT": ("投放", "Tx deposit"),
    "ZH_TX_REDEEM": ("兑换", "Tx redeem"),
    "ZH_TX_CONFIG": ("配置", "Tx config"),
    "ZH_TX_BOOT": ("开机", "Tx boot"),
    "ZH_TX_RECOVER": ("恢复", "Tx admin recover"),
    "ZH_TX_ROLE": ("角色", "Tx role"),
    "ZH_TX_OTHER": ("其他", "Tx unknown"),

    # Roles & statuses
    "ZH_ROLE_ADMIN": ("管理员", "Admin role"),
    "ZH_ROLE_USER": ("用户", "User role"),
    "ZH_ROLE_NORMAL": ("普通用户", "Regular user role"),
    "ZH_ST_ACTIVE": ("正常", "Status active"),
    "ZH_ST_LOST": ("挂失", "Status lost"),
    "ZH_ST_DELETED": ("注销", "Status deleted"),
    "ZH_LID_CLOSED": ("合", "Lid closed"),
    "ZH_LID_OPEN": ("开", "Lid open"),
    "ZH_LID_HELD_SHORT": ("停", "Lid held"),
    "ZH_FULL_YES": ("已满", "Bin full"),
    "ZH_FULL_NO": ("否", "Bin not full"),
    "ZH_FULL_UNKNOWN": ("未知", "Bin full unknown"),
    "ZH_LIGHT_ON_CHAR": ("亮", "Light on"),
    "ZH_LIGHT_OFF_CHAR": ("灭", "Light off"),

    # Home dashboard (8 lines, 2 pages of 4)
    "ZH_HOME_HDR_SAFE": (HDR + "智能垃圾桶 锁定", "Home header disarmed"),
    "ZH_HOME_HDR_ARM": (HDR + "智能垃圾桶 解锁", "Home header armed"),
    "ZH_HOME_MODE_FMT": ("模式:%s", "Home mode line"),
    "ZH_HOME_BAT_FMT": ("电量:%u.%02uV 盖:%s", "Home battery+lid line"),
    "ZH_HOME_BAT_NA_FMT": ("电量:--   盖:%s", "Home battery unknown+lid line"),
    "ZH_ENV_FMT": ("温%s%u.%uC 湿%u.%u%%", "Env temp+rh line"),
    "ZH_ENV_NA": ("温度:-- 湿度:--", "Env unknown line"),
    "ZH_HOME_DIST_FMT": ("距%umm 满:%s", "Home range+full line"),
    "ZH_HOME_DIST_NA": ("距--mm 满:未知", "Home range unknown line"),
    "ZH_HOME_LIGHT_FMT": ("光照:%u 灯:%s", "Home light+led line"),
    "ZH_HOME_LIGHT_MAN_FMT": ("光照:%u 手:%s", "Home manual light+led line"),
    "ZH_HOME_FAULT_OK": ("故障:无 系统正常", "Home no fault line"),
    "ZH_HOME_FAULT_PREFIX": ("故障:", "Home fault prefix"),
    "ZH_HOME_HINT": ("蓝键菜单 红返回", "Home bottom hint"),

    # Menu & sub-views
    "ZH_MENU_HDR_FMT": (HDR + "菜单%u/26 用户%u", "Menu header"),
    "ZH_MENU_ITEM_FMT": (CTR + "> %s", "Menu selected item"),
    "ZH_HINT_BLUE_HOLD": (CTR + "蓝键长按1秒确认", "Hint blue hold confirm"),
    "ZH_HINT_RED_BACK": (CTR + "红键返回主页", "Hint red back"),
    "ZH_HINT_RED_CANCEL": (CTR + "红键取消操作", "Hint red cancel"),
    "ZH_HINT_RED_STOP": (CTR + "红键可立即停止", "Hint red stop"),
    "ZH_HINT_AUTO_RET": (CTR + "即将自动返回", "Hint auto return"),

    # Volume editor
    "ZH_VOL_HDR": (HDR + "语音音量调节", "Volume editor header"),
    "ZH_VOL_HDR_MUTE": (HDR + "音量调节(静音)", "Volume editor muted header"),
    "ZH_VOL_VAL_FMT": (CTR + "音量: %u / 100", "Volume value"),
    "ZH_VOL_SAVE_HINT": (CTR + "旋钮调 按下保存", "Volume save hint"),
    "ZH_VOL_CANCEL_HINT": (CTR + "红键取消并恢复", "Volume cancel hint"),

    # Recent records
    "ZH_REC_HDR_FMT": (HDR + "最近记录 %u/10", "Records header"),
    "ZH_REC_SEQ_FMT": ("序号:%lu", "Record seq"),
    "ZH_REC_USER_TYPE_FMT": ("用户%u 类型:%s", "Record user+type"),
    "ZH_REC_DELTA_FMT": ("积分变动:%+ld", "Record delta"),
    "ZH_REC_CFG_NOTE": ("系统参数配置更新", "Record config note"),
    "ZH_REC_NONE": (CTR + "暂无该条记录", "No record"),
    "ZH_REC_TURN": (CTR + "旋转旋钮翻页", "Turn knob hint"),

    # Ranking
    "ZH_RANK_HDR": (HDR + "用户积分排行榜", "Ranking header"),
    "ZH_RANK_ROW_FMT": ("#%u 用户%u:%lu", "Ranking entry"),
    "ZH_RANK_EMPTY": (CTR + "暂无用户记录", "Ranking empty"),

    # Environment detail view
    "ZH_ENV_HDR": (HDR + "环境与姿态监测", "Env view header"),
    "ZH_ENV_TILT_FMT": ("横%s%u.%u 纵%s%u.%u", "Env roll+pitch degrees"),

    # Confirm / Saving / Register
    "ZH_CFM_REG_FMT": (HDR + "确认注册 %u秒", "Confirm register header"),
    "ZH_CFM_ROLE_FMT": (HDR + "确认角色 %u秒", "Confirm role header"),
    "ZH_CFM_GEN_FMT": (HDR + "确认操作 %u秒", "Confirm general header"),
    "ZH_CFM_USER_ROLE_FMT": (CTR + "用户%u:%s", "Confirm user role"),
    "ZH_CFM_USER_ST_FMT": (CTR + "用户%u设为%s", "Confirm user status"),
    "ZH_CFM_SAVE_CFG": (CTR + "保存系统参数配置", "Confirm save config"),
    "ZH_CFM_REDEEM_FMT": (CTR + "用户%u 扣减%ld分", "Confirm redeem"),
    "ZH_SAVING_HDR": (HDR + "正在保存记录", "Saving header"),
    "ZH_SAVING_L1": (CTR + "写入外部存储中", "Saving body 1"),
    "ZH_SAVING_L2": (CTR + "请稍候勿断电", "Saving body 2"),
    "ZH_REG_HDR": (HDR + "注册新卡片", "Register wait header"),
    "ZH_REG_ADMIN": (CTR + "类型:管理员卡", "Register admin card"),
    "ZH_REG_USER": (CTR + "类型:普通用户卡", "Register user card"),
    "ZH_REG_SCAN": (CTR + "请刷新的RFID卡", "Scan new card"),

    # Card view
    "ZH_CARD_HDR_FMT": (HDR + "%s%u %s", "Card header"),
    "ZH_CARD_PTS_FMT": ("积分:%lu", "Card points"),
    "ZH_CARD_CNT_FMT": ("次数:%lu", "Card count"),
    "ZH_CARD_QUERY_OK": (CTR + "查询完成 请取卡", "Card query ok"),
    "ZH_CARD_UNKNOWN_HDR": (HDR + "未识别卡片", "Unknown card header"),
    "ZH_CARD_UNKNOWN_L1": (CTR + "该卡尚未注册", "Unknown card body 1"),
    "ZH_CARD_UNKNOWN_L2": (CTR + "请使用有效卡片", "Unknown card body 2"),

    # === LIVE ACTIVITY SCREENS ===
    # Lid held (blocked / fault / storage / servo test)
    "ZH_ACT_BLK_HDR": (HDR + "投递口有遮挡", "Activity: beam blocked"),
    "ZH_ACT_BLK_L1": (CTR + "桶盖已暂停保护", "Lid paused for safety"),
    "ZH_ACT_BLK_L2": (CTR + "请先移开遮挡物", "Remove obstruction"),
    "ZH_ACT_CLOSE_MENU_HINT": (CTR + "菜单选手动关盖", "Use menu to close lid"),
    "ZH_ACT_HELD_FLT_HDR": (HDR + "桶盖安全暂停", "Activity: lid fault held"),
    "ZH_ACT_HELD_FLT_L2": (CTR + "排查后先清除故障", "Inspect then clear fault"),
    "ZH_ACT_HELD_STO_HDR": (HDR + "存储写入异常", "Activity: storage error held"),
    "ZH_ACT_HELD_STO_L1": (CTR + "本次未计入积分", "No credit recorded"),
    "ZH_ACT_HELD_STO_L2": (CTR + "请检查外部存储", "Check external NOR flash"),
    "ZH_ACT_SERVO_HDR": (HDR + "舵机标定调试", "Activity: servo calibration"),
    "ZH_ACT_SERVO_US_FMT": (CTR + "当前脉宽:%uus", "Current servo pulse us"),
    "ZH_ACT_SERVO_L2": (CTR + "桶盖保持调试位", "Lid held at test pulse"),
    "ZH_ACT_HELD_GEN_HDR": (HDR + "桶盖已暂停", "Activity: lid held generic"),
    "ZH_ACT_HELD_GEN_L1": (CTR + "请检查桶盖状态", "Check lid status"),

    # Motion & line-following activities
    "ZH_ACT_MOVE_FWD_HDR": (HDR + "遥控前进中", "Activity: manual forward"),
    "ZH_ACT_MOVE_BACK_HDR": (HDR + "遥控后退中", "Activity: manual backward"),
    "ZH_ACT_MOVE_LEFT_HDR": (HDR + "遥控左转中", "Activity: manual turn left"),
    "ZH_ACT_MOVE_RIGHT_HDR": (HDR + "遥控右转中", "Activity: manual turn right"),
    "ZH_ACT_MOVE_SPD_FMT": (CTR + "左:%+d 右:%+d", "Motor speed L/R"),
    "ZH_ACT_MOVE_SAFE_L2": (CTR + "安全监测运行中", "Safety monitoring active"),
    "ZH_ACT_LINE_HDR": (HDR + "自动循迹行驶中", "Activity: line following"),
    "ZH_ACT_LINE_TGT_FMT": (CTR + "目标站点:第%u站", "Line target station"),
    "ZH_ACT_LINE_PRG_FMT": (CTR + "已过标记:%u/%u", "Line station progress"),
    "ZH_LINE_UI_IDLE": (HDR + "手动循迹 待机", "Manual line UI standby header"),
    "ZH_LINE_UI_RUN": (HDR + "手动循迹 运行", "Manual line UI running header"),
    "ZH_LINE_UI_SEARCH": (HDR + "手动循迹 寻线", "Manual line UI searching header"),
    "ZH_LINE_UI_SNS_FMT": (CTR + "左%u 中%u 右%u %s", "Manual line UI live sensors"),
    "ZH_LINE_UI_SPD_FMT": (CTR + "速:%u%% %s", "Manual line UI speed and status"),
    "ZH_LINE_UI_OUT_FMT": (CTR + "%u%% 左%+d 右%+d", "Manual line UI live motor PWM"),
    "ZH_LINE_UI_HINT_IDLE": (CTR + "按启停 蓝换左右", "Manual line UI idle hint"),
    "ZH_LINE_UI_HINT_RUN": (CTR + "旋钮调速/按暂停", "Manual line UI run hint"),
    "ZH_LINE_DIR_NORM": ("正", "Line sensors normal order"),
    "ZH_LINE_DIR_SWAP": ("反", "Line sensors swapped order"),
    "ZH_LINE_ST_READY": ("就绪", "Manual line status ready"),
    "ZH_LINE_ST_ESTOP": ("急停中", "Manual line status estop"),
    "ZH_LINE_ST_LOST": ("已脱线", "Manual line status lost"),
    "ZH_LINE_ST_COLL": ("有碰撞", "Manual line status collision"),
    "ZH_LINE_ST_FAULT": ("有故障", "Manual line status fault"),
    "ZH_ACT_ARRIVED_HDR": (HDR + "已到达目标站点", "Activity: arrived"),
    "ZH_ACT_ARRIVED_L1": (CTR + "循迹任务已完成", "Line task complete"),
    "ZH_ACT_ARRIVED_L2": (CTR + "已切回投放模式", "Returned to deposit mode"),

    # Near sensor hint
    "ZH_ACT_NEAR_HDR": (HDR + "检测到手部靠近", "Activity: near detected"),
    "ZH_ACT_NEAR_DEP_L1": (CTR + "请先刷有效用户卡", "Deposit mode scan card first"),
    "ZH_ACT_NEAR_DEP_L2": (CTR + "验证通过后再伸手", "Wave after card verified"),
    "ZH_ACT_NEAR_REJ_L1": (CTR + "无法自动开盖", "Cannot auto open lid"),

    # Real-time fault trigger alerts
    "ZH_FLT_ALERT_COLL_HDR": (HDR + "检测到前部碰撞", "Alert: collision"),
    "ZH_FLT_ALERT_OBS_HDR": (HDR + "前方检测到障碍", "Alert: obstacle"),
    "ZH_FLT_ALERT_TILT_HDR": (HDR + "机身倾角过大", "Alert: tilt"),
    "ZH_FLT_ALERT_LINE_HDR": (HDR + "循迹偏离路线", "Alert: line lost"),
    "ZH_FLT_ALERT_CMD_HDR": (HDR + "遥控信号超时", "Alert: command timeout"),
    "ZH_FLT_ALERT_BAT_HDR": (HDR + "电池电量过低", "Alert: battery low"),
    "ZH_FLT_ALERT_LID_HDR": (HDR + "桶盖关合异常", "Alert: lid fault"),
    "ZH_FLT_ALERT_STOP_L1": (CTR + "已触发安全停机", "Safety stop engaged"),
    "ZH_FLT_ALERT_CLR_L2": (CTR + "排查后请清除故障", "Inspect then clear fault"),

    # 10. System notices & translated messages (every \n-split line <= 128px)
    "ZH_NOTICE_HDR": (HDR + "系统提示", "Notice default header"),
    "ZH_NOTICE_OK_HDR": (HDR + "操作成功", "Notice success header"),
    "ZH_NOTICE_ERR_HDR": (HDR + "操作受限", "Notice error header"),
    "ZH_MSG_BUSY_CARD": ("设备忙碌中\n当前刷卡已忽略", "Busy card ignored"),
    "ZH_MSG_AUTH_EXP": ("管理员授权已超时", "Auth expired"),
    "ZH_MSG_ALREADY_REG": ("该卡已注册\n无需重复登记", "Already registered"),
    "ZH_MSG_CFM_REG": ("请长按蓝键确认\n或按红键取消", "Confirm register"),
    "ZH_MSG_PEND_CARD": ("刷卡中断操作\n待办已取消", "Pending cancelled by card"),
    "ZH_MSG_ADMIN_60S": ("管理员认证 60秒", "Admin auth 60s"),
    "ZH_MSG_CFM_OR_BACK": ("请长按蓝键确认\n或按红键取消", "Confirm or cancel"),
    "ZH_MSG_SCAN_QUERY": ("请切查询模式\n刷用户卡再兑换", "Scan user card in query"),
    "ZH_MSG_BAL_BUSY": ("积分余额不足\n或设备正忙碌", "Balance or busy"),
    "ZH_MSG_VOL_BUSY": ("设备正忙碌中\n无法调节音量", "Volume busy"),
    "ZH_MSG_VOL_SAVING": ("正在保存音量设置", "Saving volume"),
    "ZH_MSG_VOL_ERR": ("音量保存失败\n请稍后重试", "Volume save error"),
    "ZH_MSG_VOL_SAVED_FMT": ("音量:%u/100\n设置已保存", "Volume saved"),
    "ZH_MSG_CFM_EXP_BUSY": ("确认已失效\n超时或设备忙碌", "Confirm expired/busy"),
    "ZH_MSG_COMMITTING": ("正在提交记录\n请稍候勿断电", "Committing"),
    "ZH_MSG_TX_REJ": ("交易已被拒绝\n请检查权限状态", "Transaction rejected"),
    "ZH_MSG_MODE_BUSY": ("运动或开盖中\n无法切换模式", "Mode busy"),
    "ZH_MSG_LINE_LOCK": ("未解锁或有故障\n无法启动循迹", "Line interlock"),
    "ZH_MSG_SCAN_NEW": ("请刷新的用户卡\n进行登记注册", "Scan new user card"),
    "ZH_MSG_ADMIN_REQ": ("需要管理员权限\n请先刷管理员卡", "Admin required"),
    "ZH_MSG_ADMIN_BUSY": ("需管理员权限\n且设备保持空闲", "Admin or busy"),
    "ZH_MSG_CARD_BUSY": ("读卡器正忙碌\n请稍后重试", "Card test busy"),
    "ZH_MSG_SRC_NOT_REC": ("故障源未恢复\n无法清除锁定", "Fault source not recovered"),
    "ZH_MSG_CLOSE_LOCK": ("有遮挡或未解锁\n无法手动关盖", "Close interlock"),
    "ZH_MSG_OPEN_LOCK": ("未解锁或有故障\n无法手动开盖", "Open interlock"),
    "ZH_MSG_LIGHT_OFF_MAN": ("照明已关(手动)", "Light turned off manually"),
    "ZH_MSG_LIGHT_OFF_AUTO": ("照明已关(自动)", "Light turned off auto restored"),
    "ZH_MSG_LIGHT_LOCK": ("扩展芯片离线\n无法控制照明", "Light interlock"),
    "ZH_MSG_ARM_LOCK": ("有故障或电量低\n无法解锁执行器", "Arm interlock"),
    "ZH_MSG_STOP_CANCEL": ("已紧急停车\n待办操作已取消", "Stop and cancelled"),
    "ZH_MSG_COMMITTED": ("已成功写入存储", "Committed ok"),
    "ZH_MSG_ERR_STORAGE": ("外部存储写入失败", "Storage error"),
    "ZH_MSG_TOO_MANY_ARGS": ("串口命令参数过多", "Too many args"),
    "ZH_MSG_OK_STOP": ("已执行紧急停车", "OK stop"),
    "ZH_MSG_OK_CANCEL": ("待办操作已取消", "OK cancel"),
    "ZH_MSG_ARMED": ("执行机构已解锁\n请注意操作安全", "Armed"),
    "ZH_MSG_CMD_ERR": ("命令执行失败\n请查权限与状态", "Command failed"),
    "ZH_MSG_EXPORT_CANCEL": ("数据导出已取消", "Export cancelled"),
    "ZH_MSG_INIT_ADMIN": ("账本初始化中\n就绪后刷管理卡", "Init wait admin"),
    "ZH_MSG_LOCAL_RECOVER": ("本机恢复窗口\n已开启60秒", "Local recover window"),
    "ZH_MSG_NO_AUTO_FMT": ("存储数据损坏\n已保护不格式化", "No auto format"),
    "ZH_MSG_CFM_EXPIRED": ("确认超时已取消", "Confirm expired"),
    "ZH_MSG_LOW_BAT": ("电池电量偏低\n请及时充电", "Low battery"),
    "ZH_MSG_BIN_FULL": ("垃圾桶已满\n请及时清理", "Bin full"),
    "ZH_MSG_BOOT_STO_ERR": ("启动存储记录异常", "Boot storage error"),
    "ZH_MSG_DEP_STO_ERR": ("积分存储失败\n本次未计入积分", "Deposit storage error"),
    "ZH_MSG_MODE_SW_FMT": ("已切换:%s", "Mode switched"),
    "ZH_MSG_DEP_REJ_FULL": ("桶满 无法投放", "Deposit rejected: full"),
    "ZH_MSG_DEP_REJ_BAT": ("电量低 无法投放", "Deposit rejected: low battery"),
    "ZH_MSG_DEP_REJ_ARM": ("未解锁 无法投放", "Deposit rejected: disarmed"),
    "ZH_MSG_DEP_REJ_CAL": ("未标定 无法投放", "Deposit rejected: uncalibrated"),
    "ZH_MSG_DEP_REJ_FLT": ("有故障 无法投放", "Deposit rejected: fault"),
    "ZH_MSG_DEP_REJ_RNG": ("满桶检测未就绪", "Deposit rejected: range"),
    "ZH_MSG_DEP_REJ_GEN": ("不满足投放条件", "Deposit rejected: generic"),
    "ZH_MSG_WAVE_TO_OPEN": ("验证通过 请伸手", "Card verified wave near to open"),
    "ZH_MSG_USER_QRY_FMT": ("用户%u 分:%lu\n投放次数:%lu", "Serial user query"),
}

# Sample worst-case expansions to verify static line widths stay <= 128px
WIDTH_SAMPLES = {
    "ZH_HOME_MODE_FMT": "模式:投放模式",
    "ZH_HOME_BAT_FMT": "电量:8.12V 盖:合",
    "ZH_HOME_BAT_NA_FMT": "电量:--   盖:合",
    "ZH_ENV_FMT": "温-5.5C 湿55.0%",
    "ZH_HOME_DIST_FMT": "距1500mm 满:已满",
    "ZH_HOME_LIGHT_FMT": "光照:4095 灯:灭",
    "ZH_HOME_LIGHT_MAN_FMT": "光照:4095 手:亮",
    "ZH_MENU_HDR_FMT": HDR + "菜单26/26 用户64",
    "ZH_MENU_ITEM_FMT": CTR + "> 读取测试卡块4",
    "ZH_VOL_VAL_FMT": CTR + "音量: 100 / 100",
    "ZH_REC_HDR_FMT": HDR + "最近记录 10/10",
    "ZH_REC_SEQ_FMT": "序号:4294967295",
    "ZH_REC_USER_TYPE_FMT": "用户64 类型:投放",
    "ZH_REC_DELTA_FMT": "积分变动:-10",
    "ZH_RANK_ROW_FMT": "#5 用户64:999999",
    "ZH_ENV_TILT_FMT": "横-18.0 纵-18.0",
    "ZH_CFM_REG_FMT": HDR + "确认注册 30秒",
    "ZH_CFM_ROLE_FMT": HDR + "确认角色 30秒",
    "ZH_CFM_GEN_FMT": HDR + "确认操作 30秒",
    "ZH_CFM_USER_ROLE_FMT": CTR + "用户64:普通用户",
    "ZH_CFM_USER_ST_FMT": CTR + "用户64设为正常",
    "ZH_CFM_REDEEM_FMT": CTR + "用户64 扣减10分",
    "ZH_CARD_HDR_FMT": HDR + "管理员64 正常",
    "ZH_CARD_PTS_FMT": "积分:999999",
    "ZH_CARD_CNT_FMT": "次数:4294967295",
    "ZH_ACT_SERVO_US_FMT": CTR + "当前脉宽:2100us",
    "ZH_ACT_MOVE_SPD_FMT": CTR + "左:-40 右:-40",
    "ZH_ACT_LINE_TGT_FMT": CTR + "目标站点:第2站",
    "ZH_ACT_LINE_PRG_FMT": CTR + "已过标记:2/2",
    "ZH_LINE_UI_SNS_FMT": CTR + "左1 中1 右1 反",
    "ZH_LINE_UI_SPD_FMT": CTR + "速:80% 急停中",
    "ZH_LINE_UI_OUT_FMT": CTR + "80% 左-68 右+68",
    "ZH_MSG_VOL_SAVED_FMT": "音量:100/100\n设置已保存",
    "ZH_MSG_MODE_SW_FMT": "已切换:投放模式",
    "ZH_MSG_USER_QRY_FMT": "用户64 分:999999\n投放次数:999999",
}

# Notices are wrapped across multiple lines (up to 2 lines x 128px), so skip 1-line check for ZH_MSG_*
MULTI_LINE_PREFIXES = ("ZH_MSG_",)


def pixel_width(text: str) -> int:
    w = 0
    for ch in text:
        o = ord(ch)
        if o < 0x20:
            continue
        w += 8 if o < 0x80 else 16
    return w


def c_utf8_escape(text: str) -> str:
    raw = text.encode("utf-8")
    out = []
    for b in raw:
        if 0x20 <= b <= 0x7E and b not in (ord("\\"), ord('"')):
            out.append(chr(b))
        else:
            # 3-digit octal escapes always terminate after 3 digits, never eating following hex/digits.
            out.append(f"\\{b:03o}")
    return '"' + "".join(out) + '"'


def extract_cjk_glyph(strike, cmap, ch: str) -> list[int]:
    cp = ord(ch)
    gname = cmap.get(cp)
    if not gname or gname not in strike:
        raise RuntimeError(f"Glyph missing in {NISC_FONT}: {ch!r} (U+{cp:04X})")
    data = strike[gname].imageData
    # Input: 16 rows x 2 bytes (MSB = leftmost pixel).
    # Output: 32 bytes in SSD1306 column-page order:
    #   cols[0..15]  = top 8 rows (y=0..7, bit 0 = y=0)
    #   cols[16..31] = bottom 8 rows (y=8..15, bit 0 = y=8)
    cols = [0] * 32
    for x in range(16):
        top = 0
        bot = 0
        byte_idx = x // 8
        mask = 0x80 >> (x & 7)
        for y in range(8):
            if data[y * 2 + byte_idx] & mask:
                top |= 1 << y
            if data[(y + 8) * 2 + byte_idx] & mask:
                bot |= 1 << y
        cols[x] = top
        cols[16 + x] = bot
    return cols


def render_ascii_8x16() -> list[list[int]]:
    font13 = ImageFont.truetype(str(MONACO_FONT), 13)
    # Hand-tuned 7x11 glyphs (y=3..13) matching Monaco 13px cap-height/baseline
    # for chars whose native Monaco 13px ink width is 8px.
    overrides_7x11 = {
        "4": [
            "....#..",
            "...##..",
            "..#.#..",
            "..#.#..",
            ".#..#..",
            ".#..#..",
            "#...#..",
            "#######",
            "....#..",
            "....#..",
            "....#..",
        ],
        "A": [
            "...#...",
            "..#.#..",
            "..#.#..",
            ".#...#.",
            ".#...#.",
            ".#...#.",
            ".#####.",
            "#.....#",
            "#.....#",
            "#.....#",
            "#.....#",
        ],
        "%": [
            ".##...#",
            "#..#.#.",
            "#..#.#.",
            ".##.#..",
            "....#..",
            "...#...",
            "..#....",
            "..#.##.",
            ".#.#..#",
            ".#.#..#",
            "#...##.",
        ],
    }
    glyphs = []
    for code in range(0x20, 0x7F):
        ch = chr(code)
        cols = [0] * 16
        if ch in overrides_7x11:
            rows = overrides_7x11[ch]
            for x in range(7):
                top = 0
                bot = 0
                for dy, row in enumerate(rows):
                    if row[x] == "#":
                        y = dy + 3
                        if y < 8:
                            top |= 1 << y
                        else:
                            bot |= 1 << (y - 8)
                cols[x] = top
                cols[8 + x] = bot
        elif ch != " ":
            im = Image.new("1", (16, 16), 0)
            ImageDraw.Draw(im).text((0, 0), ch, fill=1, font=font13)
            bb = im.getbbox()
            if bb:
                w = bb[2] - bb[0]
                if w <= 7:
                    ox = (7 - w) // 2 - bb[0]
                    for x in range(8):
                        sx = x - ox
                        top = 0
                        bot = 0
                        if 0 <= sx < 16:
                            for y in range(8):
                                sy0 = y - 1
                                sy1 = y + 7
                                if 0 <= sy0 < 16 and im.getpixel((sx, sy0)):
                                    top |= 1 << y
                                if 0 <= sy1 < 16 and im.getpixel((sx, sy1)):
                                    bot |= 1 << y
                        cols[x] = top
                        cols[8 + x] = bot
                else:
                    # Compress 8px rare punctuation ('&', '@', '~') horizontally into 7px
                    for x in range(7):
                        sx = bb[0] + x * w // 7
                        top = 0
                        bot = 0
                        for y in range(8):
                            sy0 = y - 1
                            sy1 = y + 7
                            if 0 <= sy0 < 16 and im.getpixel((sx, sy0)):
                                top |= 1 << y
                            if 0 <= sy1 < 16 and im.getpixel((sx, sy1)):
                                bot |= 1 << y
                        cols[x] = top
                        cols[8 + x] = bot
        glyphs.append(cols)
    return glyphs


def main() -> None:
    if not NISC_FONT.is_file():
        raise SystemExit(f"Missing font: {NISC_FONT}")
    if not MONACO_FONT.is_file():
        raise SystemExit(f"Missing font: {MONACO_FONT}")

    # 1. Validate line widths (every \n-separated line must fit within 128px)
    width_errors = []
    for key, (val, _desc) in STRINGS.items():
        sample = WIDTH_SAMPLES.get(key, val)
        if "%" in sample and key not in WIDTH_SAMPLES:
            raise SystemExit(f"Add worst-case width sample for {key}: {val!r}")
        for line in sample.split("\n"):
            w = pixel_width(line)
            if w > 128:
                width_errors.append(f"  {key}: {line!r} -> {w}px > 128px")
    if width_errors:
        raise SystemExit("Line width overflow:\n" + "\n".join(width_errors))

    # 2. Collect unique non-ASCII codepoints
    chars = set()
    for val, _desc in STRINGS.values():
        for ch in val:
            if ord(ch) >= 0x80:
                chars.add(ch)
    sorted_chars = sorted(chars, key=ord)

    # 3. Extract bitmaps
    tt = TTFont(str(NISC_FONT))
    cmap = tt.getBestCmap()
    strike = tt["bdat"].strikeData[0]
    cjk_entries = [(ord(ch), extract_cjk_glyph(strike, cmap, ch)) for ch in sorted_chars]
    ascii_entries = render_ascii_8x16()

    # 4. Write include/zh_strings.h (pure ASCII!)
    str_lines = [
        "#ifndef ZH_STRINGS_H",
        "#define ZH_STRINGS_H",
        "/* Auto-generated by tools/gen_zh_ui.py. Pure ASCII UTF-8 byte escapes. */",
        "/* Prefix \\x01: inverted centered header bar; \\x02: centered normal row. */",
    ]
    for key, (val, desc) in STRINGS.items():
        str_lines.append(f"#define {key} {c_utf8_escape(val)} /* {desc} */")
    str_lines.append("#endif")
    (ROOT / "include/zh_strings.h").write_text("\n".join(str_lines) + "\n", encoding="ascii")

    # 5. Write include/zh_font.h (pure ASCII!)
    font_lines = [
        "#ifndef ZH_FONT_H",
        "#define ZH_FONT_H",
        "#include <stdint.h>",
        "/* Auto-generated by tools/gen_zh_ui.py. */",
        "/* SSD1306 native column-page bitmaps: 8x16 ASCII + 16x16 GB18030 CJK. */",
        f"#define ZH_GLYPH_COUNT {len(cjk_entries)}u",
        "typedef struct {",
        "    uint16_t code;",
        "    uint8_t col[32];",
        "} ZhGlyph;",
        "static const uint8_t ascii_8x16[95][16] = {",
    ]
    for idx, cols in enumerate(ascii_entries):
        ch_code = 0x20 + idx
        hex_bytes = ",".join(f"0x{b:02x}" for b in cols)
        label = chr(ch_code) if ch_code not in (ord("\\"), ord("*"), ord("/")) else f"0x{ch_code:02x}"
        font_lines.append(f"    {{{hex_bytes}}}, /* '{label}' */")
    font_lines.append("};")
    font_lines.append("static const ZhGlyph zh_glyphs[ZH_GLYPH_COUNT] = {")
    for cp, cols in cjk_entries:
        hex_bytes = ",".join(f"0x{b:02x}" for b in cols)
        font_lines.append(f"    {{0x{cp:04x}u, {{{hex_bytes}}}}},")
    font_lines.append("};")
    font_lines.append("#endif")
    (ROOT / "include/zh_font.h").write_text("\n".join(font_lines) + "\n", encoding="ascii")

    cjk_bytes = len(cjk_entries) * 34
    ascii_bytes = len(ascii_entries) * 16
    print(
        f"Generated zh_strings.h ({len(STRINGS)} strings) and zh_font.h "
        f"({len(cjk_entries)} CJK glyphs = {cjk_bytes} B, 95 ASCII 8x16 = {ascii_bytes} B, "
        f"total font = {cjk_bytes + ascii_bytes} B)"
    )


if __name__ == "__main__":
    main()
