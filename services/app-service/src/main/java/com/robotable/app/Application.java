package com.robotable.app;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;

/** 요리 기록 앱 서비스: 사용자, 기록 정보, 사용자 단계 수정, 학습 동의, 주간 랭킹 (/api/app/v1). */
@SpringBootApplication
public class Application {
    public static void main(String[] args) {
        SpringApplication.run(Application.class, args);
    }
}
