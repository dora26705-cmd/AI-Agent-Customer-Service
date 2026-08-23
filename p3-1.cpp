#include <iostream>
#include <cstdlib>
using namespace std;
int main() {
    int a; 
    int c = 0; 
    if (!(cin >> a)){
        return 0;
    } 
    int *arr = new int[a];
    for (int i = 0; i < a; i++) {
        cin >> *(arr + i);
    }
    for (int i = 0; i <= a - 4; i++) {
        if (*(arr + i + 3) - *(arr + i) <= 10) {
            c++;
        }
    }
    cout << c;
for (int i = 0; i <= a - 4; i++) {
        if (*(arr + i + 3) - *(arr + i) <= 10) {
            cout << "(";
            for (int j = 0; j < 4; j++) {
                cout << *(arr + i + j);
                if (j < 3) {
                    cout << " ";
                } 
                else {
                    cout << ""; 
                }
            }
            cout << ")";
        }
    }
    cout << endl;
    delete[] arr;
    arr = nullptr;
    return 0;
}