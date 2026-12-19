#include <WiFi.h>
#include <ModbusIP_ESP8266.h>

//ModbusIP object
ModbusIP mb;

#include "secrets.h" // Local Wi-Fi settings; see secrets.example.h.
const int REG = 528;               // Modbus Hreg Offset
const int COIL_ADDRESS = 0;        // Modbus Coil Offset
IPAddress remote(192,168,100,78);  // Address of Modbus Slave device
const int LOOP_COUNT = 10;
static const int adc_pin = 34;
static const BaseType_t app_cpu_0 = 0;
static const BaseType_t app_cpu_1 = 1;
static QueueHandle_t led_msg;
static QueueHandle_t status_msg;
static QueueHandle_t msg_Q1;
uint16_t res = 0;
bool coil_status = false;
uint8_t show = LOOP_COUNT;
static hw_timer_t *timer = NULL; 
static const uint16_t timer_div = 8; 
static const uint64_t timer_max_count = 1000000; 


void IRAM_ATTR onTimer() {

  BaseType_t taskWoken = pdFALSE; 

  int potA = 0;

  if(taskWoken == pdTRUE) {
    portYIELD_FROM_ISR();
  }

  potA = analogRead(adc_pin);

  if(xQueueSendFromISR(msg_Q1, &potA, &taskWoken) == pdTRUE){
    
  }else{
    
  }
}


void print_serial(void* parameter)
{

char c; 
char msg[20];
int idx = 0;
memset(msg, 0, 20);
int output = 0;
String com;


while(1){

if(Serial.available() > 0){

  c = Serial.read();

  if ((c == '\n') || (c == '\r')){
 
    com = msg; 
      if (com == "pass") {
        output = 1;
      }
      else if(com == "reject"){
        output = 2;
      }
      else{
        output = 0;
      }
      if(output > 0){
        if(xQueueSend(led_msg, &output, portMAX_DELAY) == pdTRUE){
          Serial.print(com);
          Serial.println(" was send to output task");
        }
      }
      else{
        Serial.print(com);
        Serial.println(" - Error comand");
      }
    memset(msg, 0, 20);
    idx = 0;
  }
  else{
    //Serial.print(c);
    if (idx < 20 - 1) {
    msg[idx] = c;
    idx++;
    }
  }
}
 vTaskDelay(1/portTICK_PERIOD_MS);
} 
}



void output(void* parameter){

int output = 0;

while(1)
{

  if(xQueueReceive(led_msg, (void* ) &output, 0) == pdTRUE){
    
    switch(output){

      case 1: digitalWrite(2, 1);
              break;
      case 2: digitalWrite(32,1);
              break;
      default: digitalWrite(2,0);
               digitalWrite(32,0);
               break;
    }
    vTaskDelay(1000/portTICK_PERIOD_MS);
  }
  else{
      digitalWrite(2,0);
      digitalWrite(32,0);
  }


  vTaskDelay(1/portTICK_PERIOD_MS);
}


}

void ADC_motor(void* parameter){

int reading = 0;

while(1){

  if(xQueueReceive(msg_Q1 ,&reading , portMAX_DELAY) == pdTRUE){

    Serial.println(reading);

  }

vTaskDelay(1/portTICK_PERIOD_MS);

}

}


void wifi_TCP(void* parameter){


unsigned long currentMillis = 0;



while(1){

if((WiFi.status() == WL_CONNECTED)){
  if (mb.isConnected(remote)) {   // Check if connection to Modbus Slave is established
    mb.readCoil(remote, COIL_ADDRESS, &coil_status);  // Initiate Read Coil from Modbus Slave
    mb.readHreg(remote, REG, &res);  // Initiate Read Coil from Modbus Slave
    currentMillis = 0;
    digitalWrite(33,0);
  }else{
    mb.connect(remote);           // Try to connect if no connection
    currentMillis = millis();
    if (currentMillis >= 5000) {
    digitalWrite(33,1);
    Serial.println("fault: server is out");
  }
  else{
    Serial.println("connecting to server");
    digitalWrite(33,0);
  }
  }
  mb.task();                      // Common local Modbus task
  vTaskDelay(100/portTICK_PERIOD_MS);                     // Pulling interval
  if (!show--) {                   // Display Slave register value one time per second (with default settings)
    // Serial.println(res);
    // Serial.println(coil_status);
    show = LOOP_COUNT;
  }
}
else{
  Serial.println("wifi is out");
}

}
}

void timer_setup(void){
   timer = timerBegin(10000000);  // Timer counts at 10 MHz

  if (timer == NULL) {
    Serial.println("Timer creation failed");
    return;
  }
  timerAttachInterrupt(timer, &onTimer);

  timerAlarm(timer, 1000000, true, 0);
  Serial.println("timer setup is done");

}

void setup(){
  
  Serial.begin(115200);
  pinMode(2,  OUTPUT);
  pinMode(32, OUTPUT);
  pinMode(33, OUTPUT);
  analogReadResolution(12);
  vTaskDelay(1000/portTICK_PERIOD_MS);


  Serial.print("Connecting to ");
  Serial.println(ssid);
  WiFi.begin(ssid, password);
  
  
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }

  Serial.println("");
  Serial.println("WiFi connected");
  Serial.println("IP address: ");
  Serial.println(WiFi.localIP());

  mb.client();

  Serial.println("Starting the program");

  led_msg = xQueueCreate(1, sizeof(int));
  msg_Q1 = xQueueCreate(1, sizeof(int));
  status_msg = xQueueCreate(1, sizeof(String));



  xTaskCreatePinnedToCore(wifi_TCP,"wifi_tcp_com", 4096, NULL, 1, NULL, app_cpu_0);
  xTaskCreatePinnedToCore(ADC_motor,"ADC_motor_pwm", 1024, NULL, 1, NULL, app_cpu_1);
  xTaskCreatePinnedToCore(print_serial,"print_to_serial", 1024, NULL, 2, NULL, app_cpu_1);
  xTaskCreatePinnedToCore(output,"output_of_yolo", 1024, NULL, 1, NULL, app_cpu_0);

  timer_setup();


  Serial.println("task creation is done");



}

void loop() {
  
  vTaskDelay(1/portTICK_PERIOD_MS);
  // put your main code here, to run repeatedly:

}
