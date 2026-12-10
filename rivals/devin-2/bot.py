"""All In bot: equity-table preflop with fold-equity shove maths, hand-class postflop,
and per-seat opponent tendencies. Standard library and allin only; no file access."""

import random

from allin.bot import Action, Bot

# Preflop equities x1000, strongest first. Columns: vs 1..5 random hands, then heads-up
# vs the top 2,4,6,8,10,13,16,20,25,30,40,50,65,80,100% of hands (Monte Carlo, 6000 deals).
_TABLE = """
AA 845 737 633 562 494 804 805 837 847 851 852 854 852 855 861 860 863 854 851 850
KK 827 679 577 493 429 656 715 721 710 713 732 742 737 760 749 782 796 807 813 820
QQ 796 644 527 467 384 497 629 621 638 658 674 676 687 708 705 724 750 764 791 797
JJ 775 605 477 400 337 362 547 550 587 608 615 641 650 654 677 692 706 743 760 771
TT 754 575 447 360 301 204 466 511 522 541 589 597 610 627 640 660 674 702 718 754
99 721 534 412 318 265 186 395 455 459 504 541 550 576 582 610 625 643 661 693 720
88 685 508 378 296 232 190 316 419 428 460 505 515 531 556 580 586 616 634 654 697
AQs 672 485 399 333 297 385 407 428 486 519 572 578 603 626 626 647 657 652 663 667
AKs 665 498 424 354 308 402 461 534 563 588 622 631 639 650 659 665 686 674 679 666
77 660 481 336 277 222 196 243 367 390 443 470 491 503 540 552 570 580 606 627 669
AKo 660 476 384 338 270 376 420 500 536 568 612 624 629 630 653 654 662 660 662 646
ATs 656 470 369 305 267 302 360 354 392 397 482 505 548 565 580 604 613 625 641 655
AJs 650 475 380 314 279 331 392 378 434 462 518 546 577 586 608 624 642 642 653 649
AQo 636 464 364 311 259 331 369 405 454 496 556 562 589 596 614 628 643 643 641 650
KQs 631 471 389 329 278 346 376 364 400 411 412 466 472 499 520 560 578 615 622 636
KJs 630 460 364 300 267 299 370 364 386 397 400 423 449 463 499 533 570 594 623 614
ATo 630 449 341 262 228 270 334 316 354 370 456 486 518 537 568 570 602 598 611 635
AJo 629 459 347 286 248 294 350 340 401 420 490 532 567 572 589 600 611 632 633 641
66 629 424 317 244 199 189 237 350 367 401 459 471 494 505 539 553 577 581 596 631
A9s 628 441 342 279 246 300 336 326 336 360 421 459 489 525 551 577 589 613 612 628
KTs 623 447 343 289 250 262 361 350 358 373 387 388 421 455 465 517 552 588 603 616
A8s 615 443 339 272 224 298 327 319 339 346 386 441 461 502 524 556 566 592 622 614
KQo 610 447 359 292 246 306 368 339 353 374 387 416 441 477 485 545 564 592 602 605
A9o 607 418 313 248 206 253 302 285 313 326 393 426 467 486 523 551 568 597 590 609
A7s 606 423 327 266 220 301 305 308 336 339 382 419 456 474 502 542 552 582 592 611
A8o 606 401 300 230 187 258 289 272 309 316 358 393 443 470 493 529 555 577 588 592
55 603 408 289 218 191 187 234 344 379 394 432 451 479 491 515 528 536 560 571 605
KJo 600 440 345 273 239 256 344 338 336 348 359 403 416 452 459 525 559 586 596 602
A4s 599 402 310 253 212 313 316 325 342 354 365 407 428 448 473 505 530 553 566 587
A5s 598 413 331 259 223 305 320 314 340 354 382 405 425 457 478 515 538 558 573 598
A6s 598 417 329 250 207 288 308 303 336 330 358 412 429 458 499 512 537 565 584 594
K9s 596 408 326 274 238 274 331 344 350 351 349 364 399 419 444 490 527 558 575 596
KTo 596 428 319 257 220 229 322 320 318 330 348 362 382 425 448 490 529 571 579 605
K8s 594 404 310 246 220 260 304 316 316 351 350 341 372 395 407 456 493 528 554 590
QJs 594 438 356 303 267 276 362 356 375 376 392 385 414 436 443 477 507 550 570 609
QTs 592 426 347 295 258 234 335 361 333 367 374 383 388 418 422 464 494 548 564 591
A6o 588 367 284 211 176 253 262 262 304 300 327 382 404 430 462 503 514 548 565 570
QJo 587 407 330 273 230 231 330 339 336 345 357 361 374 412 399 460 479 533 559 575
A5o 586 381 283 219 171 270 283 286 302 303 334 382 402 438 449 497 532 530 565 578
QTo 585 410 306 255 211 197 310 311 304 339 339 361 366 368 396 437 478 523 546 583
K7s 584 392 297 243 209 256 290 313 324 336 347 351 376 386 407 443 487 531 557 579
A7o 582 398 298 230 184 259 267 274 294 304 342 379 415 446 469 502 534 552 579 582
K9o 581 386 299 230 199 216 289 300 313 322 319 322 353 380 413 467 519 535 547 589
A3s 580 392 297 240 207 307 323 310 331 344 364 408 432 446 460 499 525 547 567 588
44 578 378 261 209 174 188 230 348 384 375 427 440 448 470 489 496 519 534 542 577
JTs 573 410 342 290 252 215 348 357 369 366 388 384 399 408 419 433 468 504 545 573
A2s 573 380 298 240 198 291 310 310 339 359 373 412 428 436 474 497 519 534 556 572
Q9s 572 409 312 264 227 232 314 327 347 351 361 371 387 392 402 445 484 524 554 566
A4o 564 361 275 207 173 272 276 276 299 306 339 369 399 412 451 487 505 534 546 572
K5s 560 376 287 241 195 256 296 310 322 328 330 343 356 386 393 426 480 521 533 551
J9s 560 393 315 261 221 227 308 347 360 358 361 368 379 393 396 412 435 485 523 561
K8o 559 366 260 211 177 220 270 287 282 310 305 316 339 356 381 428 478 511 530 554
A3o 556 362 262 205 163 264 269 269 298 316 325 381 390 423 433 467 498 530 543 549
K4s 555 375 274 220 196 246 276 311 326 329 342 348 352 372 382 408 450 499 525 535
A2o 555 345 260 204 163 265 281 263 306 302 339 364 385 405 430 469 494 507 524 559
K6o 550 351 253 203 152 214 260 278 277 300 304 305 334 349 359 414 440 490 519 538
Q9o 550 371 294 229 184 202 276 293 309 328 319 328 340 345 368 411 443 495 515 550
K6s 549 380 297 230 199 264 298 319 320 334 340 342 366 372 402 446 470 513 543 566
Q7s 546 367 271 219 197 220 268 286 312 330 334 346 358 363 366 394 438 484 512 543
JTo 546 392 304 248 207 185 316 330 312 329 354 354 363 374 390 406 436 490 524 550
K3s 541 354 272 225 176 248 287 309 320 316 335 341 355 375 385 419 455 486 512 544
K7o 540 364 272 204 171 218 247 272 283 298 305 312 338 348 380 426 462 516 523 549
K2s 540 351 255 210 183 252 285 306 308 333 334 330 341 369 373 414 446 481 503 530
Q8s 540 392 304 241 203 232 286 316 319 334 345 353 373 373 386 422 430 494 537 550
J8s 539 373 289 238 209 217 300 321 327 344 347 355 376 378 386 393 405 467 510 545
33 539 335 246 191 166 178 233 341 364 384 422 438 450 465 481 501 485 500 512 535
J9o 537 359 280 229 192 187 271 314 322 318 336 347 348 359 369 385 414 465 498 537
Q6s 536 346 267 214 183 223 275 298 309 324 346 353 352 356 380 386 413 464 503 534
T9s 534 382 316 268 232 206 312 345 343 358 370 381 377 398 401 417 430 471 498 543
K5o 532 343 246 192 156 211 252 278 283 302 309 305 321 341 365 390 428 478 512 534
J7s 531 353 268 220 189 206 267 305 317 330 336 354 364 363 367 378 399 443 490 529
Q8o 529 361 274 205 176 186 254 276 296 301 301 307 322 346 350 378 428 474 501 541
Q7o 528 322 233 180 155 187 239 254 265 283 302 300 317 329 342 359 408 447 478 512
T8s 524 364 295 251 210 195 291 314 324 346 355 374 385 383 397 393 416 433 480 526
Q5s 523 347 260 209 176 228 278 298 311 334 334 345 348 364 367 379 413 451 495 537
K3o 522 323 228 175 143 207 247 270 269 281 290 285 323 341 339 380 416 472 477 504
Q4s 517 336 259 205 182 229 273 287 303 323 325 334 347 345 365 378 406 449 482 526
K4o 517 331 240 176 152 220 263 270 275 292 298 306 336 337 343 394 424 471 489 518
T9o 516 360 284 227 190 160 264 304 306 312 345 341 347 357 368 369 404 434 478 512
Q3s 514 330 256 204 172 223 265 288 307 310 334 345 337 337 350 366 399 439 483 506
J6s 510 344 255 201 165 193 260 297 305 306 335 336 346 361 359 368 387 415 473 512
98s 507 358 274 230 207 211 275 331 335 351 356 369 375 384 406 391 411 428 460 508
T6s 507 320 247 200 170 173 254 305 310 307 327 345 348 352 376 374 374 394 458 491
T7s 505 348 275 223 183 186 258 312 305 319 346 360 359 370 383 386 397 431 457 507
J8o 503 349 260 214 166 168 255 280 296 298 322 320 341 341 360 361 390 444 486 510
J5s 503 329 239 200 173 191 267 288 320 307 324 342 333 344 362 362 378 422 463 497
Q5o 500 310 226 172 141 188 236 257 277 283 302 306 302 323 317 356 370 431 466 499
K2o 499 308 227 173 133 209 248 254 267 287 285 296 319 333 343 371 404 446 482 507
J7o 499 314 233 180 146 163 230 274 283 282 302 307 321 328 337 330 361 416 457 491
22 495 312 217 178 160 176 222 336 368 380 413 425 438 446 465 462 465 490 495 511
97s 495 336 260 221 186 199 257 310 320 332 345 364 373 381 395 396 400 416 455 500
Q2s 494 327 252 191 166 216 266 286 303 323 328 329 336 347 345 374 391 428 472 494
Q6o 493 318 233 173 145 187 236 257 276 297 300 312 314 316 340 359 379 445 477 499
Q4o 492 300 219 159 140 185 235 260 279 275 293 298 307 322 330 345 374 421 455 497
98o 492 326 250 212 165 163 240 291 301 330 320 335 344 345 359 360 393 395 436 486
T8o 490 325 245 202 176 160 255 290 285 308 321 327 344 350 354 375 384 413 451 505
J4s 489 314 240 202 165 191 262 291 316 307 331 345 328 353 362 372 379 402 448 486
J6o 486 298 219 161 133 154 223 259 265 282 284 309 300 320 325 334 348 394 441 475
J3s 485 307 237 195 163 191 255 289 305 310 321 330 334 337 351 365 375 408 444 474
87s 483 342 265 225 192 221 260 311 332 344 356 356 370 390 396 402 401 401 431 474
Q2o 480 287 206 152 119 178 222 242 264 274 295 297 291 310 296 329 347 399 437 477
Q3o 480 295 213 156 128 185 225 254 257 282 291 300 300 312 321 335 361 406 439 482
96s 475 323 245 206 177 188 250 301 304 334 344 361 348 371 380 376 400 396 437 480
J2s 474 298 232 191 152 181 256 279 293 302 333 332 337 345 343 353 354 395 435 462
T7o 472 312 230 173 145 146 224 269 276 283 302 321 338 317 335 349 363 380 440 481
J5o 470 295 207 157 122 153 233 267 263 275 296 294 294 308 330 325 348 388 421 479
97o 467 308 225 183 146 160 216 271 282 306 318 326 339 331 363 362 353 378 422 464
T5s 465 313 237 188 152 169 248 283 300 304 322 320 321 339 348 341 358 383 425 474
T3s 461 299 214 171 146 155 240 280 276 298 313 333 335 334 348 350 370 365 417 458
J4o 460 285 198 157 126 144 218 254 273 267 284 290 295 307 325 321 344 380 421 462
96o 458 281 220 173 130 158 215 270 281 288 305 313 319 332 338 335 357 365 392 434
T4s 456 313 232 185 146 163 237 280 298 298 322 325 343 341 350 358 374 380 419 463
J3o 453 268 189 142 127 148 226 259 264 275 284 288 298 313 308 328 340 371 394 453
T6o 452 286 214 170 145 138 219 249 263 276 301 312 313 323 322 337 341 372 399 441
95s 452 298 231 186 161 183 236 287 314 303 321 333 341 354 368 355 370 377 418 451
87o 451 302 229 180 156 167 211 273 291 306 320 335 338 351 352 351 373 382 402 454
86s 451 326 246 204 175 197 239 301 316 324 344 362 354 370 382 386 395 401 426 461
J2o 448 271 185 146 119 141 208 253 260 268 286 286 292 294 307 305 317 358 404 453
76s 446 319 244 218 182 222 232 297 320 324 353 361 383 376 390 389 404 398 429 464
T2s 444 285 223 180 144 155 236 268 281 286 308 318 324 326 327 351 367 377 406 445
93s 444 276 208 179 142 166 222 267 291 302 325 321 328 326 341 360 346 362 388 439
85s 442 302 234 196 170 199 233 294 304 320 325 342 353 356 366 380 374 390 406 446
75s 441 303 233 186 171 210 226 288 310 325 350 351 353 352 368 364 388 388 394 438
T5o 439 276 186 154 117 122 208 242 244 255 287 285 289 301 317 305 326 349 398 449
94s 432 289 222 173 151 168 224 276 289 297 311 314 327 334 342 347 347 351 394 434
T4o 432 268 191 138 116 126 201 250 255 272 290 301 297 305 310 326 322 346 384 437
86o 430 276 207 166 134 164 195 258 278 303 305 319 322 332 346 351 354 374 391 430
T3o 428 255 191 144 105 120 200 235 235 255 286 294 298 293 302 315 326 346 388 412
65s 426 293 247 201 158 223 238 306 313 327 346 357 373 375 384 381 396 395 400 426
76o 426 274 215 175 136 188 200 248 276 290 318 323 340 348 347 348 349 370 393 424
84s 422 285 218 166 152 184 214 280 300 310 319 332 335 356 352 358 357 361 384 427
T2o 422 239 168 132 107 110 198 243 235 262 280 289 290 304 300 309 321 341 379 410
74s 420 290 220 183 149 201 214 277 311 310 327 341 353 347 364 373 371 366 379 422
54s 420 288 231 196 168 214 242 297 321 319 342 366 363 362 383 378 389 395 389 417
83s 420 268 204 162 132 166 198 261 278 302 320 315 332 336 327 339 362 355 365 410
64s 419 279 211 182 166 201 227 291 312 310 329 336 342 346 364 375 373 375 399 420
95o 414 265 175 145 123 139 198 248 273 272 286 295 309 306 330 326 334 347 375 427
92s 413 278 202 165 139 157 230 257 280 302 309 326 331 331 336 343 351 357 382 425
85o 410 267 189 150 122 156 200 250 278 279 297 309 309 334 342 327 339 358 365 415
73s 402 268 206 166 139 178 191 270 281 296 322 319 330 337 340 339 353 367 379 394
82s 402 249 203 163 136 162 193 257 278 289 299 318 316 327 342 344 341 351 370 405
65o 400 268 199 160 133 188 200 260 284 298 317 317 329 330 340 346 358 372 367 401
53s 397 265 216 185 149 211 232 295 301 313 326 335 339 351 358 367 372 368 381 402
94o 397 246 176 134 108 121 193 244 250 261 271 285 293 294 308 314 317 334 360 404
93o 394 240 164 134 99 128 188 240 254 267 280 283 288 290 311 315 306 322 352 388
75o 392 262 201 160 134 174 189 250 264 278 304 316 306 321 337 335 348 349 367 415
63s 391 275 203 162 144 191 215 278 297 300 316 326 330 331 345 361 368 364 376 399
84o 389 241 166 139 108 139 176 242 249 274 277 289 296 304 310 314 334 330 344 390
43s 388 271 201 171 149 205 238 286 303 317 342 335 344 350 353 368 366 363 385 389
74o 386 246 176 144 111 146 173 244 258 279 297 303 300 308 317 324 330 352 344 384
92o 385 223 164 118 98 124 183 226 246 252 272 273 289 285 300 312 314 314 343 383
72s 380 247 180 155 130 166 185 254 268 277 298 304 327 321 337 329 332 335 344 389
54o 379 252 187 156 128 184 203 261 286 287 318 311 313 319 334 349 353 360 359 385
52s 379 248 197 165 145 187 213 271 299 307 323 318 326 327 330 350 351 357 358 382
64o 379 253 194 140 119 161 192 243 270 274 294 313 318 308 338 333 346 341 355 378
83o 378 224 150 120 92 122 164 225 238 254 260 281 286 297 302 306 304 321 322 381
62s 369 253 186 158 135 168 195 259 282 286 304 314 322 330 331 344 336 344 352 376
42s 369 249 201 157 137 191 206 270 291 301 321 321 339 347 349 357 352 339 344 367
82o 366 214 146 114 95 119 169 228 235 253 263 270 281 287 290 292 308 324 332 372
73o 361 225 161 126 106 132 156 224 241 264 273 284 295 299 313 305 318 322 333 359
53o 359 236 173 145 108 154 197 250 272 277 290 304 306 314 327 334 335 354 326 365
32s 359 238 184 148 132 183 207 264 296 285 314 323 327 339 330 336 328 350 355 367
43o 358 225 162 130 102 163 197 242 262 280 302 300 310 307 306 327 326 319 344 345
63o 356 230 161 128 106 147 180 233 255 270 284 289 296 310 313 318 333 335 332 361
52o 352 214 154 123 106 144 177 240 258 264 286 293 293 302 310 320 311 330 314 332
62o 351 200 156 114 90 135 154 232 243 247 280 276 287 294 294 294 308 303 322 339
72o 344 211 142 109 89 121 132 211 227 245 262 272 287 289 292 298 302 306 311 344
32o 333 201 141 102 86 140 164 238 252 248 275 275 288 291 290 293 299 310 310 328
42o 332 207 147 124 103 137 167 240 270 259 275 276 292 300 297 315 299 309 329 343
"""

_XS = (0.02, 0.04, 0.06, 0.08, 0.10, 0.13, 0.16, 0.20, 0.25, 0.30, 0.40, 0.50, 0.65, 0.80, 1.0)
_EQ = {}
_PCT = {}


def _build():
    acc = 0
    for line in _TABLE.strip().split("\n"):
        parts = line.split()
        name = parts[0]
        _EQ[name] = tuple(int(v) / 1000.0 for v in parts[1:])
        acc += 6 if len(name) == 2 else (4 if name[2] == "s" else 12)
        _PCT[name] = acc / 1326.0


_build()

_RV = {r: i + 2 for i, r in enumerate("23456789TJQKA")}


def _key(hole):
    a, b = hole[0], hole[1]
    ra, rb = _RV[a[0]], _RV[b[0]]
    if ra < rb:
        a, b, ra, rb = b, a, rb, ra
    if ra == rb:
        return a[0] + b[0]
    return a[0] + b[0] + ("s" if a[1] == b[1] else "o")


def _eq_range(key, x):
    t = _EQ[key]
    if x <= _XS[0]:
        return t[5]
    if x >= 1.0:
        return t[19]
    for i in range(1, 15):
        if x <= _XS[i]:
            lo = _XS[i - 1]
            f = (x - lo) / (_XS[i] - lo)
            return t[4 + i] + f * (t[5 + i] - t[4 + i])
    return t[19]


def _eq_rand(key, n):
    return _EQ[key][max(1, min(5, n)) - 1]


def _clamp(x, lo, hi):
    return lo if x < lo else hi if x > hi else x


def _straight_high(mask):
    if mask & (1 << 14):
        mask |= 2
    for top in range(14, 4, -1):
        m = 0x1F << (top - 4)
        if mask & m == m:
            return top
    return 0


def _cat(cards):
    rc = {}
    sc = {}
    for r, s in cards:
        rc[r] = rc.get(r, 0) + 1
        sc[s] = sc.get(s, 0) + 1
    fl = None
    for s, n in sc.items():
        if n >= 5:
            fl = s
    mask = 0
    for r in rc:
        mask |= 1 << r
    if fl is not None:
        fm = 0
        for r, s in cards:
            if s == fl:
                fm |= 1 << r
        if _straight_high(fm):
            return 8
    counts = sorted(rc.values(), reverse=True)
    counts.append(0)
    if counts[0] == 4:
        return 7
    if counts[0] == 3 and counts[1] >= 2:
        return 6
    if fl is not None:
        return 5
    if _straight_high(mask):
        return 4
    if counts[0] == 3:
        return 3
    if counts[0] == 2 and counts[1] == 2:
        return 2
    if counts[0] == 2:
        return 1
    return 0


def _strength(hole, board):
    """(made strength vs one hand in [0,1], outs to improve, board danger)."""
    H = [(_RV[c[0]], c[1]) for c in hole]
    B = [(_RV[c[0]], c[1]) for c in board]
    allc = H + B
    cat = _cat(allc)
    bcat = _cat(B)
    h1, h2 = max(H[0][0], H[1][0]), min(H[0][0], H[1][0])
    ub = sorted({r for r, _ in B}, reverse=True)
    bsuit = {}
    for _, s in B:
        bsuit[s] = bsuit.get(s, 0) + 1
    max_bsuit = max(bsuit.values())
    bmask = 0
    for r in ub:
        bmask |= 1 << r
    lowm = bmask | 2 if bmask & (1 << 14) else bmask
    conn = 0
    for lo in range(1, 11):
        c = bin(lowm & (0x1F << lo)).count("1")
        if c > conn:
            conn = c
    paired = len(ub) < len(B)
    danger = 0.0
    if max_bsuit == 3:
        danger += 0.07
    elif max_bsuit >= 4:
        danger += 0.16
    if conn == 3:
        danger += 0.04
    elif conn >= 4:
        danger += 0.10
    if paired:
        danger += 0.04

    pair_rank = 0
    if cat > bcat and cat >= 7:
        s = 0.99
    elif cat == 6 and cat > bcat:
        s = 0.92
    elif cat == 5 and cat > bcat:
        fs = None
        for su in "cdhs":
            if sum(1 for _, x in allc if x == su) >= 5:
                fs = su
        mine = [r for r, x in H if x == fs]
        onboard = {r for r, x in B if x == fs}
        top = max(mine) if mine else 2
        higher = sum(1 for r in range(top + 1, 15) if r not in onboard)
        s = 0.97 - 0.035 * higher - (0.08 if paired else 0.0)
        if len(mine) == 1 and bsuit.get(fs, 0) >= 4:
            s -= 0.05
        s = max(s, 0.6)
    elif cat == 4 and cat > bcat:
        s = 0.87 - (0.10 if max_bsuit == 3 else 0.25 if max_bsuit >= 4 else 0.0)
        s -= 0.08 if paired else 0.0
        s -= 0.07 if conn >= 4 else 0.0
    elif cat == 3 and cat > bcat:
        if h1 == h2:
            s = 0.93 - danger
        else:
            trip = h1 if h1 in ub else h2
            kick = h2 if trip == h1 else h1
            s = 0.80 + 0.01 * (kick - 9) - danger
    elif cat == 2 and cat > bcat and h1 != h2 and h1 in ub and h2 in ub:
        s = 0.83 + (0.02 if h1 == ub[0] else 0.0) - danger
    elif cat > bcat or (cat >= 1 and h1 == h2):
        if h1 == h2:
            pair_rank = h1
            if h1 > ub[0]:
                s = 0.78 + 0.012 * (h1 - 10)
            elif len(ub) > 1 and h1 > ub[1]:
                s = 0.50
            else:
                s = 0.34
        else:
            pr = h1 if h1 in ub else h2
            kick = h2 if pr == h1 else h1
            pair_rank = pr
            if pr == ub[0]:
                s = 0.63 + 0.011 * (kick - 8) + (0.03 if kick == 14 else 0.0)
            elif len(ub) > 1 and pr == ub[1]:
                s = 0.47 + 0.004 * (kick - 8)
            else:
                s = 0.35
        s -= 0.8 * danger
    else:
        s = 0.05 + 0.012 * max(0, h1 - 6) + 0.005 * max(0, h2 - 6)
        if cat >= 4:
            s = 0.30

    outs = 0.0
    if len(B) < 5:
        fd = False
        if cat < 5:
            for su in "cdhs":
                if sum(1 for _, x in allc if x == su) == 4 and any(x == su for _, x in H):
                    outs += 9
                    fd = True
        if cat < 4:
            amask = 0
            for r, _ in allc:
                amask |= 1 << r
            comp = 0
            for r in range(2, 15):
                if not (amask >> r) & 1:
                    if _straight_high(amask | (1 << r)) and not _straight_high(bmask | (1 << r)):
                        comp += 1
            outs += (3 if fd else 4) * min(comp, 2)
        if s < 0.2:
            outs += 1.5 * sum(1 for h in (h1, h2) if h > ub[0])
        elif pair_rank and s < 0.55:
            outs += 2
    return _clamp(s, 0.01, 0.995), min(outs, 15.0), danger


def _u(x, alpha):
    return x ** alpha if x > 0 else 0.0


class AllInBot(Bot):
    def __init__(self):
        self.rng = random.Random()
        self._reset()

    def _reset(self):
        self.last_hand = 10 ** 9
        self.seen = 0
        self.counted = set()
        self.st = {}

    # ---------- bookkeeping ----------
    def _s(self, seat):
        d = self.st.get(seat)
        if d is None:
            # preflop seen, vpip, pfr, postflop actions, postflop aggressive, facing-bet, folds
            d = [0, 0, 0, 0, 0, 0, 0]
            self.st[seat] = d
        return d

    def _observe(self, state):
        if state.hand_number != self.last_hand:
            if state.hand_number < self.last_hand:
                self.st = {}
            self.last_hand = state.hand_number
            self.seen = 0
            self.counted = set()
        hist = state.history
        for i in range(self.seen, len(hist)):
            m = hist[i]
            if m.seat == state.seat:
                continue
            d = self._s(m.seat)
            k = m.action.kind
            if m.street == "preflop":
                if m.seat not in self.counted:
                    self.counted.add(m.seat)
                    d[0] += 1
                    if k == "call" or k == "raise":
                        d[1] += 1
                    if k == "raise":
                        d[2] += 1
            else:
                d[3] += 1
                if k == "raise":
                    d[4] += 1
            if k != "check":
                d[5] += 1
                if k == "fold":
                    d[6] += 1
        self.seen = len(hist)

    def _vpip(self, s):
        d = self._s(s)
        return (d[1] + 0.28 * 8) / (d[0] + 8)

    def _pfr(self, s):
        d = self._s(s)
        return (d[2] + 0.17 * 8) / (d[0] + 8)

    def _agg(self, s):
        d = self._s(s)
        return (d[4] + 0.33 * 8) / (d[3] + 8)

    def _foldrate(self, s):
        d = self._s(s)
        return (d[6] + 0.45 * 8) / (d[5] + 8)

    # ---------- entry ----------
    def act(self, state):
        try:
            self._observe(state)
        except Exception:
            self.seen = len(state.history)
        try:
            a = self._decide(state)
        except Exception:
            a = None
        return self._legal(a, state)

    @staticmethod
    def _legal(a, state):
        try:
            if isinstance(a, Action):
                if a.kind == "raise":
                    lo, hi = state.min_raise_to, state.max_raise_to
                    if lo is None or hi is None:
                        return Action.call()
                    return Action.raise_to(int(min(max(int(a.amount), lo), hi)))
                if a.kind == "fold" and state.to_call == 0:
                    return Action.check()
                if a.kind == "check" and state.to_call > 0:
                    return Action.fold()
                if a.kind in ("fold", "check", "call"):
                    return a
        except Exception:
            pass
        return Action.check() if state.to_call == 0 else Action.fold()

    def _decide(self, st):
        key = _key(st.hole_cards)
        n = len(st.stacks)
        alive = sum(1 for s in range(n) if st.stacks[s] > 0 or st.in_hand[s])
        self.alpha = 1.0 if alive <= 2 else 0.86 + 0.025 * (6 - min(alive, 6))
        if st.street == "preflop":
            return self._preflop(st, key)
        return self._postflop(st, key)

    def _raise(self, st, target):
        if st.min_raise_to is None or st.max_raise_to is None:
            return Action.call()
        me = st.seat
        total = st.stacks[me] + st.bets[me]
        target = int(target)
        if target >= 0.7 * total:
            target = st.max_raise_to
        return Action.raise_to(min(max(target, st.min_raise_to), st.max_raise_to))

    def _shove(self, st):
        if st.min_raise_to is None or st.max_raise_to is None:
            return Action.call()
        return Action.raise_to(st.max_raise_to)

    # ---------- preflop ----------
    def _call_width(self, st, s, need):
        need_bb = max(need / st.big_blind, 1.0)
        w = 0.03 + 3.0 / need_bb
        w *= _clamp(self._vpip(s) / 0.28, 0.6, 3.0)
        return _clamp(w, 0.04, 1.0)

    def _allin_ev(self, st, key, callers):
        """Utility gain of moving all in now. callers: (seat, p_call, range width when calling)."""
        me = st.seat
        stack = st.stacks[me]
        bet = st.bets[me]
        total = stack + bet
        pot = st.pot
        a = self.alpha
        p_none = 1.0
        ev = 0.0
        for s, p, w in callers:
            their = st.stacks[s] + st.bets[s]
            risk = min(total, their) - bet
            need = min(total, their) - st.bets[s]
            if risk <= 0 or need <= 0:
                continue
            e = _eq_range(key, w)
            ev += p_none * p * (e * _u(stack + pot + need, a) + (1 - e) * _u(stack - risk, a))
            p_none *= 1 - p
        ev += p_none * _u(stack + pot, a)
        return ev - _u(stack, a)

    def _call_ev(self, st, eq, call_amt):
        stack = st.stacks[st.seat]
        a = self.alpha
        pot = st.pot - max(0, st.to_call - stack)
        return eq * _u(stack + pot, a) + (1 - eq) * _u(stack - call_amt, a) - _u(stack, a)

    def _preflop(self, st, key):
        me = st.seat
        bb = st.big_blind
        n = len(st.stacks)
        stack = st.stacks[me]
        chips = stack + st.bets[me]
        opps = [s for s in range(n) if s != me and st.in_hand[s]]
        if not opps:
            return Action.check() if st.to_call == 0 else Action.call()
        eff = min(chips, max(st.stacks[s] + st.bets[s] for s in opps))
        eff_bb = eff / bb
        pf = [m for m in st.history if m.street == "preflop"]
        acted = {m.seat for m in pf}
        raises = [m for m in pf if m.action.kind == "raise"]
        behind = [s for s in opps if st.stacks[s] > 0 and s not in acted]
        pct = _PCT[key]
        if not raises:
            limpers = [s for s in opps if s in acted]
            return self._unopened(st, key, pct, behind, limpers, eff_bb, chips, opps)
        return self._facing(st, key, pct, raises, behind, eff_bb, chips, opps)

    def _unopened(self, st, key, pct, behind, limpers, eff_bb, chips, opps):
        bb = st.big_blind
        nb = len(behind)
        nl = len(limpers)
        free = st.to_call == 0
        if eff_bb <= 14 or (nl and eff_bb <= 18):
            callers = []
            for s in behind + limpers:
                if st.stacks[s] > 0:
                    w = self._call_width(st, s, min(chips, st.stacks[s] + st.bets[s]) - st.bets[s])
                    callers.append((s, w, w))
            gain = self._allin_ev(st, key, callers)
            stack = st.stacks[st.seat]
            alt = 0.0
            if free:
                alt = _eq_rand(key, len(opps)) * st.pot * 0.6 * self.alpha * max(stack, 1) ** (self.alpha - 1)
            if gain > alt:
                return self._shove(st)
            return Action.check() if free else Action.fold()

        widths = {0: 0.10, 1: 0.48, 2: 0.42, 3: 0.29, 4: 0.21, 5: 0.16}
        width = widths.get(nb, 0.14)
        if behind:
            fr = sum(self._foldrate(s) for s in behind) / nb
            width *= _clamp(fr / 0.45, 0.65, 1.5)
        if nl:
            width *= 0.5
        size = (2.5 if eff_bb > 40 else 2.2) * bb + nl * bb
        if nb == 1 and not free:
            size = 3.0 * bb
        if free:
            # big blind with limpers: raise strong hands, check the rest
            if pct <= 0.07 or (pct <= 0.12 and nl <= 1):
                return self._raise(st, (3.5 + nl) * bb)
            return Action.check()
        if pct <= width:
            if size >= 0.38 * chips:
                return self._shove(st)
            return self._raise(st, size)
        if nb == 1 and st.to_call <= bb / 2 + 1 and pct <= 0.7 and self._pfr(behind[0]) < 0.25:
            return Action.call()
        if nl and eff_bb > 30 and pct <= 0.33 and (key[0] == key[1] or key.endswith("s")):
            return Action.call()
        return Action.fold()

    def _facing(self, st, key, pct, raises, behind, eff_bb, chips, opps):
        me = st.seat
        bb = st.big_blind
        stack = st.stacks[me]
        last = raises[-1]
        raiser = last.seat
        nr = len(raises)
        r_allin = st.stacks[raiser] == 0
        r_bb = (st.stacks[raiser] + st.bets[raiser]) / bb
        if nr == 1:
            base = 0.20
            if r_allin:
                base = 0.40 if r_bb <= 10 else 0.30 if r_bb <= 16 else 0.15
        elif nr == 2:
            base = 0.075 if not (r_allin and r_bb <= 15) else 0.16
        else:
            base = 0.035
        x = _clamp(base * _clamp(self._pfr(raiser) / 0.17, 0.5, 3.5), 0.015, 1.0)
        eq = _eq_range(key, x)
        cold = [s for s in opps if s != raiser and st.bets[s] >= st.bets[raiser] and s in {m.seat for m in raises} | {
            m.seat for m in st.history if m.street == "preflop" and m.action.kind == "call"}]
        if cold:
            eq *= _eq_rand(key, 1 + len(cold)) / _eq_rand(key, 1)
        eq *= 0.975 ** len(behind)
        to_call = st.to_call
        call_amt = min(to_call, stack)
        need = call_amt / (st.pot + call_amt)
        can_raise = st.min_raise_to is not None

        if r_allin or call_amt >= 0.4 * stack or eff_bb <= 14:
            # all-in territory: choose between fold, call and moving in
            call_gain = self._call_ev(st, eq, call_amt) if (r_allin or call_amt >= stack) else None
            shove_gain = None
            if can_raise:
                callers = []
                if not r_allin:
                    cf = 0.55 if nr == 1 else 0.75
                    callers.append((raiser, cf, x * cf))
                for s in behind:
                    w = self._call_width(st, s, min(chips, st.stacks[s] + st.bets[s]) - st.bets[s])
                    callers.append((s, w * 0.6, w * 0.6))
                for s in cold:
                    if st.stacks[s] > 0:
                        callers.append((s, 0.3, x * 0.5))
                shove_gain = self._allin_ev(st, key, callers)
            best = 0.0
            act = Action.fold()
            if call_gain is not None and call_gain > best:
                best, act = call_gain, Action.call()
            if shove_gain is not None and shove_gain > best:
                best, act = shove_gain, self._shove(st)
            if call_gain is None and shove_gain is None:
                if self._call_ev(st, eq, call_amt) > 0:
                    act = Action.call()
            return act

        # deeper stacks
        if eq >= (0.62 if nr >= 2 else 0.585) and can_raise:
            mult = 3.0 if nr == 1 else 2.3
            target = last.action.amount * mult + len(cold) * last.action.amount
            if target >= 0.33 * chips or nr >= 3:
                return self._shove(st)
            return self._raise(st, target)
        if (nr == 1 and can_raise and x >= 0.28 and not cold and len(behind) <= 2
                and 0.08 < pct <= 0.30 and key.endswith("s") and self.rng.random() < 0.3):
            return self._raise(st, last.action.amount * 3.2)
        implied = 0.0
        if eff_bb > 25 and (key[0] == key[1] or (key.endswith("s") and (key[0] == "A" or abs(_RV[key[0]] - _RV[key[1]]) <= 2))):
            implied = min(0.10, (eff_bb - 25) * 0.003)
        oop = 0.04 if behind or me in self._blind_seats(st) else 0.0
        if eq + implied - oop >= need + 0.02 and pct <= 0.55 and call_amt <= 0.25 * stack:
            return Action.call()
        if nr == 1 and me in self._blind_seats(st) and need <= 0.25 and pct <= 0.45 and eq - 0.02 >= need:
            return Action.call()
        return Action.fold()

    @staticmethod
    def _blind_seats(st):
        n = len(st.stacks)
        alive = [s for s in ((st.button + 1 + i) % n for i in range(n)) if st.stacks[s] > 0 or st.in_hand[s]]
        if len(alive) == 2:
            return (st.button, alive[0] if alive[0] != st.button else alive[1])
        return tuple(alive[:2])

    # ---------- postflop ----------
    def _postflop(self, st, key):
        me = st.seat
        n_seats = len(st.stacks)
        opps = [s for s in range(n_seats) if s != me and st.in_hand[s]]
        if not opps:
            return Action.check() if st.to_call == 0 else Action.call()
        live = [s for s in opps if st.stacks[s] > 0]
        n = len(opps)
        s_raw, outs, danger = _strength(st.hole_cards, st.board)
        street = st.street
        s_n = s_raw ** (1 + 0.75 * (n - 1))
        if street == "flop":
            dn = outs / 47.0
            da = 1 - (1 - outs / 47.0) * (1 - outs / 46.0)
        elif street == "turn":
            dn = da = outs / 46.0
        else:
            dn = da = 0.0
        e_all = s_n + (1 - s_n) * da * 0.85
        e_st = s_n + (1 - s_n) * dn * 0.85
        pot = st.pot
        to_call = st.to_call
        stack = st.stacks[me]
        can_raise = st.min_raise_to is not None
        pf_raises = [m for m in st.history if m.street == "preflop" and m.action.kind == "raise"]
        i_pfr = bool(pf_raises) and pf_raises[-1].seat == me
        moves = [m for m in st.history if m.street == street]
        fr = sum(self._foldrate(s) for s in opps) / n
        rng = self.rng.random()

        if to_call == 0:
            if not live or not can_raise:
                return Action.check()
            value_th = 0.60 if street != "river" else 0.62
            if fr < 0.32:
                value_th -= 0.05
            if s_n >= value_th:
                if s_raw >= 0.9 and danger < 0.05 and n == 1 and street == "flop" and rng < 0.25:
                    return Action.check()
                frac = 0.75 if (s_raw >= 0.85 or danger >= 0.1) else 0.55
                return self._bet(st, frac)
            if outs >= 8 and street != "river" and n <= 2 and rng < (0.6 if fr >= 0.35 else 0.3):
                return self._bet(st, 0.6)
            if (i_pfr and street == "flop" and n <= 2 and not moves) or (i_pfr and street == "flop" and n == 1):
                p = (0.65 if n == 1 else 0.3) * _clamp(fr / 0.45, 0.4, 1.3)
                if danger >= 0.1:
                    p *= 0.6
                if rng < p:
                    return self._bet(st, 0.45)
            if street == "river" and n == 1 and s_raw < 0.15 and fr > 0.5 and rng < 0.18:
                return self._bet(st, 0.6)
            return Action.check()

        raises_here = [m for m in moves if m.action.kind == "raise"]
        bettor = raises_here[-1].seat if raises_here else opps[0]
        i_raised = any(m.seat == me for m in raises_here)
        before = max(pot - to_call, 1)
        ratio = to_call / before
        disc = 0.05 + 0.10 * min(ratio, 1.5)
        if len(raises_here) >= 2:
            disc += 0.06 * (len(raises_here) - 1)
        if i_raised:
            disc += 0.06
        disc *= _clamp(0.33 / self._agg(bettor), 0.45, 1.4)
        e_face = e_st - disc
        e_face_all = e_all - disc
        call_amt = min(to_call, stack)
        need = call_amt / (pot + call_amt)
        remaining = stack - call_amt
        commit = call_amt >= 0.5 * stack or remaining < 0.35 * (pot + call_amt)

        if commit:
            if e_face_all >= need + 0.03:
                if can_raise and not i_raised and s_raw >= 0.7:
                    return self._shove(st)
                return Action.call()
            return Action.fold()
        if can_raise and live and s_raw - 0.5 * disc >= 0.80 and len(raises_here) <= 2:
            target = max(st.bets) + 0.9 * (pot + to_call)
            return self._raise(st, target)
        if (can_raise and live and street == "flop" and outs >= 12 and n == 1 and not i_raised
                and rng < 0.4):
            return self._raise(st, max(st.bets) + 0.9 * (pot + to_call))
        implied = 0.0
        if street != "river" and outs >= 4:
            deep = min(stack, max(st.stacks[s] for s in opps))
            if deep > 2 * pot:
                implied = 0.04 if outs >= 8 else 0.02
        if e_face + implied >= need:
            return Action.call()
        return Action.fold()

    def _bet(self, st, frac):
        return self._raise(st, max(st.bets) + frac * (st.pot + st.to_call))
