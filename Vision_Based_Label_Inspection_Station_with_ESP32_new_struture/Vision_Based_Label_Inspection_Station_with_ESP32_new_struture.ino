/*
 * Vision-Based Label Inspection Station - ESP32 DevKit
 * Version: v0.1.0 - Firmware Cleanup
 * Author: abdelrauf-44
 */

#include <WiFi.h>
#include <ModbusIP_ESP8266.h>
#include "secrets.h"

ModbusIP mb;
const int holding_register_address = 528;
const int bottle_coil_address = 0;
const int label_coil_address = 1;
IPAddress modbus_server(192, 168, 100, 78);

// ESP32 DevKit GPIO assignments.
const uint8_t green_led_pin = 16;   // Labeled bottle (coil 1)
const uint8_t yellow_led_pin = 17;  // Modbus server disconnected
const uint8_t pwm_led_pin = 5;
const uint8_t onboard_led_pin = 2;  // Bottle detected (coil 0)
const uint8_t motor_in1_pin = 22;
const uint8_t motor_in2_pin = 19;

static const BaseType_t network_core = 0;
static const BaseType_t control_core = 1;
static QueueHandle_t output_queue;
static QueueHandle_t serial_log_queue;

// Modbus read requests update these values when mb.task() handles their replies.
uint16_t holding_register_value = 0;
bool inspection_coils[2] = {false, false};
static hw_timer_t* motor_timer = NULL;

const int pwm_frequency = 5000;
const int pwm_resolution = 8;

struct print_msg {
  char task_name[16];
  char message[64];
};

void print_serial(void* parameter) {
  print_msg serial_msg;
  char command_buffer[20] = {0};
  size_t buffer_index = 0;
  int output_command = 0;
  String command_text;

  while (1) {
    if (xQueueReceive(serial_log_queue, &serial_msg, 10) == pdTRUE) {
      Serial.print(serial_msg.task_name);
      Serial.print(": ");
      Serial.println(serial_msg.message);
    }

    if (Serial.available() > 0) {
      char received_char = Serial.read();

      // A newline or carriage return ends the command.
      if (received_char == '\n' || received_char == '\r') {
        command_text = command_buffer;
        if (command_text == "start") {
          output_command = 3;
        } else if (command_text == "stop") {
          output_command = 4;
        } else {
          output_command = 0;
        }

        if (output_command > 0) {
          if (xQueueSend(output_queue, &output_command, portMAX_DELAY) == pdTRUE) {
            Serial.print(command_text);
            Serial.println(" was send to output task");
          }
        } else {
          Serial.print(command_text);
          Serial.println(" - Error comand");
        }

        memset(command_buffer, 0, sizeof(command_buffer));
        buffer_index = 0;
      } else if (buffer_index < sizeof(command_buffer) - 1) {
        command_buffer[buffer_index] = received_char;
        buffer_index++;
      }
    }

    vTaskDelay(1 / portTICK_PERIOD_MS);
  }
}

void output(void* parameter) {
  print_msg output_msg;
  strcpy(output_msg.task_name, "output");

  int output_command = 0;
  bool onboard_led_on = false;
  bool yellow_led_on = false;
  bool motor_enabled = false;
  bool motor_run_blocked = false;
  bool motor_timer_started = false;

  while (1) {
    if (xQueueReceive(output_queue, &output_command, 0) == pdTRUE) {
      switch (output_command) {
        case 1:  // Bottle detected.
          digitalWrite(onboard_led_pin, HIGH);
          strcpy(output_msg.message, "Bottle detected");
          xQueueSend(serial_log_queue, &output_msg, 0);
          onboard_led_on = true;
          timerWrite(motor_timer, 0);
          motor_run_blocked = true;
          break;

        case 2:  // Modbus server disconnected.
          digitalWrite(yellow_led_pin, HIGH);
          yellow_led_on = true;
          break;

        case 3:  // Serial start command.
          motor_enabled = true;
          motor_run_blocked = false;
          motor_timer_started = false;
          break;

        case 4:  // Serial stop command.
          motor_enabled = false;
          timerStop(motor_timer);
          break;

        default:  // No bottle detected (coil value 0).
          digitalWrite(onboard_led_pin, LOW);
          digitalWrite(yellow_led_pin, LOW);
          yellow_led_on = false;
          onboard_led_on = false;
          strcpy(output_msg.message, "No bottle detected");
          xQueueSend(serial_log_queue, &output_msg, 0);
          break;
      }
    } else {
      digitalWrite(onboard_led_pin, onboard_led_on);
      digitalWrite(yellow_led_pin, yellow_led_on);
    }

    // Only run the motor when it is enabled and no bottle is detected.
    if (!onboard_led_on && motor_enabled) {
      if (!motor_run_blocked) {
        if (!motor_timer_started) {
          timerStart(motor_timer);
          motor_timer_started = true;
        } else {
          // A 10 MHz timer counts 10,000,000 ticks per second.
          unsigned long run_seconds = timerRead(motor_timer) / 10000000;
          if (run_seconds >= 10) {
            digitalWrite(motor_in1_pin, LOW);
            digitalWrite(motor_in2_pin, LOW);
            motor_run_blocked = true;
            timerWrite(motor_timer, 0);
            timerStop(motor_timer);
            strcpy(output_msg.message, "Saving power");
            xQueueSend(serial_log_queue, &output_msg, 0);
          } else {
            digitalWrite(motor_in1_pin, HIGH);
            digitalWrite(motor_in2_pin, LOW);
          }
        }
      } else {
        digitalWrite(motor_in1_pin, LOW);
        digitalWrite(motor_in2_pin, LOW);
      }
    } else {
      digitalWrite(motor_in1_pin, LOW);
      digitalWrite(motor_in2_pin, LOW);
      motor_timer_started = false;
      motor_run_blocked = false;
    }

    vTaskDelay(1 / portTICK_PERIOD_MS);
  }
}

void wifi_TCP(void* parameter) {
  print_msg wifi_msg;
  strcpy(wifi_msg.task_name, "wifi_TCP");

  int output_command = 0;
  uint16_t coil_transaction = 0;

  while (1) {
    if (WiFi.status() == WL_CONNECTED) {
      if (mb.isConnected(modbus_server)) {
        if (!mb.isTransaction(coil_transaction)) {
          // Read both coils from address 0 in one request.
          coil_transaction = mb.readCoil(modbus_server, bottle_coil_address, inspection_coils, 2,
            [](Modbus::ResultCode result, uint16_t, void*) {
              digitalWrite(green_led_pin,
                           result == Modbus::EX_SUCCESS && inspection_coils[label_coil_address] ? HIGH : LOW);
              return true;
            });
          if (coil_transaction == 0) {
            digitalWrite(green_led_pin, LOW);
          }
        }
        mb.readHreg(modbus_server, holding_register_address, &holding_register_value);
        output_command = 0;
      } else {
        digitalWrite(green_led_pin, LOW);
        mb.connect(modbus_server);
        output_command = 2;
      }

      // Process replies before sending the latest detection state to output().
      mb.task();
      if (output_command != 2) {
        output_command = int(inspection_coils[bottle_coil_address]);
        xQueueSend(output_queue, &output_command, 0);
      } else {
        strcpy(wifi_msg.message, "server is out");
        xQueueSend(serial_log_queue, &wifi_msg, 0);
        xQueueSend(output_queue, &output_command, 0);
      }
    } else {
      digitalWrite(green_led_pin, LOW);
      strcpy(wifi_msg.message, "wifi is out");
      xQueueSend(serial_log_queue, &wifi_msg, 0);
    }

    vTaskDelay(1 / portTICK_PERIOD_MS);
  }
}

void timer_setup(void) {
  motor_timer = timerBegin(10000000);  // Count at 10 MHz.
  if (motor_timer == NULL) {
    Serial.println("Timer creation failed");
    return;
  }

  timerWrite(motor_timer, 0);
  timerStop(motor_timer);
  Serial.println("timer setup is done");
}

void setup() {
  Serial.begin(115200);
  pinMode(onboard_led_pin, OUTPUT);
  pinMode(yellow_led_pin, OUTPUT);
  pinMode(green_led_pin, OUTPUT);
  digitalWrite(green_led_pin, LOW);
  pinMode(motor_in1_pin, OUTPUT);
  pinMode(motor_in2_pin, OUTPUT);
  ledcAttach(pwm_led_pin, pwm_frequency, pwm_resolution);

  analogReadResolution(8);
  vTaskDelay(1000 / portTICK_PERIOD_MS);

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
  output_queue = xQueueCreate(1, sizeof(int));
  serial_log_queue = xQueueCreate(10, sizeof(print_msg));
  timer_setup();

  xTaskCreatePinnedToCore(wifi_TCP, "wifi_tcp_com", 4096, NULL, 2, NULL, network_core);
  xTaskCreatePinnedToCore(print_serial, "print_to_serial", 1024, NULL, 1, NULL, control_core);
  xTaskCreatePinnedToCore(output, "output_of_yolo", 1024, NULL, 1, NULL, control_core);

  Serial.println("task creation is done");
}

void loop() {
  // The FreeRTOS tasks do the work.
  vTaskDelay(1 / portTICK_PERIOD_MS);
}
