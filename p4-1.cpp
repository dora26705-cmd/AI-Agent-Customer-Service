#include<cstdlib>
#include<iostream>
using namespace std;
int main(){
    int scores[6][6]={0};
    int map[6][6];
    int count=0;
    for(int i=0;i<6;i++){
        for(int j=0;j<6;j++){
            cin>>map[i][j];
            if(map[i][j]!=0){
                scores[i][j]=1;
            }
        }
    }
    for(int i=0;i<6;i++){
    for(int j=0;j<6;j++){
     if(map[i][j]==2){
        for(int k=0;k+1+j<6;k++){
            if(map[i][j+k+1]!=1 &&scores[i][j+1+k] ==0){
                scores[i][j+k+1] =1;
            }
            if(map[i][j+k+1]==1)break;
        }
        for(int k=0;j-1-k>=0;k++){
            if(map[i][j-1-k]!=1 &&scores[i][j-1-k] ==0){
                scores[i][j-1-k] =1;
            }
            if(map[i][j-1-k]==1)break;
        }
        for(int k=0;k+1+i<6;k++){
            if(map[k+1+i][j]!=1 &&scores[k+1+i][j] ==0){
                scores[k+1+i][j] =1;
            }
            if(map[k+1+i][j]==1)break;
        }
        for(int k=0;i-1-k>=0;k++){
            if(map[i-1-k][j]!=1 &&scores[i-1-k][j] ==0){
                scores[i-1-k][j] =1;
            }
            if(map[i-1-k][j]==1)break;
        }
    }
}
    }
    for(int i=0;i<6;i++){
    for(int j=0;j<6;j++){
        if(scores[i][j]==0){
            count++;
        }
    }
}
cout<<count<<endl;
for(int i=0;i<6;i++){
    for(int j=0;j<6;j++){
        if(scores[i][j]==0){
            cout<<"x ";
        }
        else{
            cout<<map[i][j]<<" ";
        }
    }
    cout<<endl;
}
return 0;
}