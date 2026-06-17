#include <LiquidCrystal.h>

LiquidCrystal lcd(7, 6, A0, A1, A2, A3);

#define pinoVerde 2
#define pinoVermelho 3
#define pinoBuzzer 4

void setup() {
  Serial.begin(9600); 
  
  lcd.begin(16, 2);
  pinMode(pinoVerde, OUTPUT);
  pinMode(pinoVermelho, OUTPUT);
  pinMode(pinoBuzzer, OUTPUT);

  telaAguardando();
}

void telaAguardando() {
  lcd.clear();
  lcd.setCursor(0, 0);
  lcd.print("TOTEM BIOMETRICO");
  lcd.setCursor(0, 1);
  lcd.print("AGUARDANDO ROSTO"); 
}

void loop() {
  // O Arduino agora só REAGE aos comandos que o Python envia
  if (Serial.available() > 0) {
    String msg = Serial.readStringUntil('\n'); 
    msg.trim();

    int index1 = msg.indexOf(';');
    int index2 = msg.lastIndexOf(';');
    
    if (index1 == -1 || index2 == -1) return; // Segurança contra lixo na serial

    String tipo = msg.substring(0, index1);
    String nome = msg.substring(index1 + 1, index2);
    String hora = msg.substring(index2 + 1);

    lcd.clear();

    if (tipo == "E") {
      lcd.setCursor(0, 0); lcd.print("Entrada: " + hora);
      lcd.setCursor(0, 1); lcd.print(nome);
      sucesso();
    } 
    else if (tipo == "S") { 
      lcd.setCursor(0, 0); lcd.print("Saida: " + hora);
      lcd.setCursor(0, 1); lcd.print(nome);
      sucesso();
    } 
    else if (tipo == "D") { 
      lcd.setCursor(0, 0); lcd.print("Acesso Negado!");
      lcd.setCursor(0, 1); lcd.print(nome.length() > 0 ? nome : "Nao Reconhecido");
      erro();
    }
    else if (tipo == "B") {
      lcd.setCursor(0, 0); lcd.print("Limite Atingido");
      lcd.setCursor(0, 1); lcd.print(nome);
      erro();
    }
    else if (tipo == "T") {
      lcd.setCursor(0, 0); lcd.print("Erro no Banco");
      lcd.setCursor(0, 1); lcd.print("Tente Novamente");
      erro();
    }
    else if (tipo == "I") {
      // Feedback visual em tempo real do sistema Web (Sem LEDs ou Buzzer)
      lcd.setCursor(0, 0); lcd.print(nome);
      lcd.setCursor(0, 1); lcd.print(hora);
    }
  }
}

void sucesso() {
  digitalWrite(pinoVerde, HIGH);
  tone(pinoBuzzer, 1000, 200); delay(100); tone(pinoBuzzer, 1200, 200);
  delay(3000); 
  digitalWrite(pinoVerde, LOW);
  telaAguardando();
}

void erro() {
  digitalWrite(pinoVermelho, HIGH);
  tone(pinoBuzzer, 300, 600); // Som mais grave
  delay(3000); 
  digitalWrite(pinoVermelho, LOW);
  telaAguardando();
}
