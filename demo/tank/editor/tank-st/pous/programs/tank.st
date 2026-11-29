PROGRAM tank
  VAR
    level : INT AT %IW0;
    stop_input : BOOL AT %IX0.3;
    pump : BOOL AT %QX0.0;
    alarm : BOOL AT %QX0.1;
    low_req : BOOL;
    high_req : BOOL;
    LOW_LEVEL : INT := 300;
    HIGH_LEVEL : INT := 800;
    ALARM_LEVEL : INT := 950;
  END_VAR

low_req := level < LOW_LEVEL;
high_req := level > HIGH_LEVEL;
alarm := level > ALARM_LEVEL;
pump := (low_req OR pump) AND NOT high_req AND NOT stop_input;

END_PROGRAM
