package com.robotable.service;

import java.util.Map;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;

public class Problem extends RuntimeException {
    final int status;
    final String code;
    Problem(int status, String code) { super(code); this.status=status; this.code=code; }
}

@RestControllerAdvice
class SafeErrors {
    @ExceptionHandler(org.springframework.web.multipart.MaxUploadSizeExceededException.class)
    ResponseEntity<?> tooLarge(Exception e) {return problem(new Problem(413,"media_too_large"));}
    @ExceptionHandler({org.springframework.web.multipart.MultipartException.class,org.springframework.web.multipart.support.MissingServletRequestPartException.class})
    ResponseEntity<?> multipart(Exception e) {return problem(new Problem(400,"invalid_multipart"));}
    @ExceptionHandler(Problem.class)
    ResponseEntity<?> problem(Problem e) {
        return ResponseEntity.status(e.status).body(Map.of("error", Map.of(
            "code",e.code,"message_key",e.code,"retryable",false)));
    }
    @ExceptionHandler({org.springframework.web.bind.MethodArgumentNotValidException.class,
        org.springframework.http.converter.HttpMessageNotReadableException.class,
        org.springframework.web.method.annotation.MethodArgumentTypeMismatchException.class,
        org.springframework.web.bind.MissingRequestHeaderException.class,
        org.springframework.web.bind.MissingServletRequestParameterException.class})
    ResponseEntity<?> invalid(Exception e) { return problem(new Problem(400,"invalid_input")); }
    @ExceptionHandler(Exception.class)
    ResponseEntity<?> unexpected(Exception e) { return problem(new Problem(500,"service_error")); }
}
