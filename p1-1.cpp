#include <iostream>
#include <cstdlib>
using namespace std;
int c(char *ptr) {
    int  l= 0;
    while (*(ptr + l) != '\0') {
        l++;
    }
    return l;
}
int main(){
    char scores[128];
    int a = 1;
    int b = 0;
    int count = 0;
    if (!(cin >> scores)) {
         return 0;
    }
    count = c(scores);
    for (int i = 0; i < count/2; i++) {
        if (*(scores + i) == *(scores + count - 1 - i)) {
            a = 1; 
        } 
        else {
            a = 0;
            break;
        }
    }
    if (a == 1) {
        cout << "TRUE";
    } else {
        cout << "FALSE";
    }
    return 0;
}