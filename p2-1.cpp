#include <iostream>
#include <cstdlib>
using namespace std;
int c(int n) {
    if (n == 0) {
        return 1;
    }
    if (n == 1){
        return 1;
    }
    return c(n - 1) + c(n - 2);
}

int main() {
    int n;
    if (cin >> n) {
        if (n >= 0 && n <= 20) {
            cout << c(n) << endl;
        }
    }
    return 0;
}