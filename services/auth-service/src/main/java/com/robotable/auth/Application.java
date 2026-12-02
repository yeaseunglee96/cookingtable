package com.robotable.auth;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;

/** 운영 로그인 담당: 카카오·구글 로그인을 받아 우리 접근 토큰(JWT, RS256)을 발급하고 공개키를 공개한다 (/api/auth). */
@SpringBootApplication
public class Application {
    public static void main(String[] args) {
        SpringApplication.run(Application.class, args);
    }
}
